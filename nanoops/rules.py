"""Deterministic rules first. The tiny model only explains what rules found
(or answers when no rule matches) — it never invents the diagnosis."""
import re
from dataclasses import dataclass, field

@dataclass
class Finding:
    id: str
    title: dict
    cause: dict
    fix: list
    severity: str = "high"
    evidence: str = ""

# fix commands are language-neutral; title/cause in en/gu/hi
RULES = [
 dict(id="port-in-use", pat=r"(address already in use|EADDRINUSE|bind.*already in use|port is already allocated)",
   title=dict(en="Port already in use", gu="Port already use ma chhe", hi="Port pehle se use me hai"),
   cause=dict(en="Another process/container is already listening on this port.",
              gu="Bijo process ke container aa port par already listen kare chhe.",
              hi="Koi dusra process/container is port par pehle se sun raha hai."),
   fix=["docker ps  # find who owns the port", "ss -tlnp | grep <port>", "Change the host port, e.g. -p 8081:8080, or stop the other container"]),
 dict(id="oomkilled", pat=r"(OOMKilled|exit code 137|exited with code 137|out of memory|Cannot allocate memory)",
   title=dict(en="Killed for using too much memory (OOM)", gu="Memory vadhare vapri etle kill thayu (OOM)", hi="Zyada memory use karne par kill hua (OOM)"),
   cause=dict(en="The container hit its memory limit (exit 137 = SIGKILL, usually the OOM killer).",
              gu="Container memory limit ne adi gayu (exit 137 = SIGKILL, mota bhage OOM killer).",
              hi="Container memory limit tak pahunch gaya (exit 137 = SIGKILL, aksar OOM killer)."),
   fix=["docker stats  # watch real memory use", "Raise the limit: --memory=1g or deploy.resources.limits.memory in compose", "Check for a memory leak / unbounded cache in the app"]),
 dict(id="permission-denied", pat=r"(permission denied|EACCES|operation not permitted)",
   title=dict(en="Permission denied", gu="Permission nathi malti", hi="Permission nahi mil rahi"),
   cause=dict(en="The process user cannot read/write the file or volume (often a root-owned bind mount vs non-root container user).",
              gu="Process user file/volume read-write kari shakto nathi (ghanivar root-owned bind mount vs non-root container user).",
              hi="Process user file/volume read-write nahi kar pa raha (aksar root-owned bind mount vs non-root container user)."),
   fix=["ls -la <path>  # check owner on host", "chown -R 1000:1000 <path>  # match container user id", "Or run once with --user root to confirm, then fix ownership properly"]),
 dict(id="connection-refused", pat=r"(connection refused|ECONNREFUSED|connect: connection refused)",
   title=dict(en="Connection refused", gu="Connection refuse thayu", hi="Connection refuse hua"),
   cause=dict(en="Nothing is listening on that host:port — wrong port, service down, or using localhost inside a container instead of the service name.",
              gu="Te host:port par kai listen nathi kartu — khoto port, service down, ke container ni andar service name ne badle localhost vaprayu chhe.",
              hi="Us host:port par kuch sun nahi raha — galat port, service down, ya container ke andar service name ki jagah localhost use hua hai."),
   fix=["docker ps  # is the target container up and which port?", "Inside compose, use the service name (e.g. db:5432), not localhost", "curl -v localhost:<port> from the host to test"]),
 dict(id="dns-failure", pat=r"(no such host|name or service not known|EAI_AGAIN|temporary failure in name resolution|NXDOMAIN)",
   title=dict(en="DNS name not resolving", gu="DNS name resolve nathi thatu", hi="DNS name resolve nahi ho raha"),
   cause=dict(en="The hostname does not exist in this network — typo, wrong compose network, or the service is not defined.",
              gu="Aa network ma hostname exist nathi — typo, khotu compose network, ke service define j nathi.",
              hi="Is network me hostname exist nahi karta — typo, galat compose network, ya service define hi nahi hai."),
   fix=["docker network inspect <network>  # list containers on it", "Check the service name spelling in compose", "docker exec <c> nslookup <host>"]),
 dict(id="image-pull", pat=r"(manifest unknown|pull access denied|image.*not found|ErrImagePull|ImagePullBackOff|repository does not exist)",
   title=dict(en="Image cannot be pulled", gu="Image pull nathi thati", hi="Image pull nahi ho rahi"),
   cause=dict(en="Wrong image name/tag, private repo without login, or the tag does not exist for this architecture.",
              gu="Khotu image name/tag, login vagar private repo, ke aa architecture mate tag exist nathi.",
              hi="Galat image name/tag, bina login private repo, ya is architecture ke liye tag exist nahi karta."),
   fix=["docker pull <image>:<tag>  # test directly", "docker login  # for private registries", "Check available tags on the registry page"]),
 dict(id="crashloop", pat=r"(CrashLoopBackOff|restarting failed container|back-off restarting)",
   title=dict(en="Container keeps crashing (CrashLoopBackOff)", gu="Container varamvar crash thay chhe (CrashLoopBackOff)", hi="Container baar-baar crash ho raha hai (CrashLoopBackOff)"),
   cause=dict(en="The app starts then exits — bad config, missing env/secret, or it cannot reach a dependency at startup.",
              gu="App start thai ne tarat bandh thay chhe — khotu config, missing env/secret, ke startup ma dependency nathi malti.",
              hi="App start hokar turant band ho jata hai — galat config, missing env/secret, ya startup me dependency nahi milti."),
   fix=["kubectl logs <pod> --previous  # logs of the crashed run", "kubectl describe pod <pod>  # events + exit code", "Check env vars, secrets and config mounts"]),
 dict(id="no-space", pat=r"(no space left on device|ENOSPC|disk quota exceeded)",
   title=dict(en="Disk full", gu="Disk full thai gai chhe", hi="Disk full ho gayi hai"),
   cause=dict(en="The host disk (often Docker images/volumes/logs) is full.",
              gu="Host disk (ghaṇivar Docker images/volumes/logs) full chhe.",
              hi="Host disk (aksar Docker images/volumes/logs) full hai."),
   fix=["df -h", "docker system df", "docker system prune  # careful: removes unused images/containers"]),
 dict(id="exec-format", pat=r"(exec format error|exec /.*: exec format)",
   title=dict(en="Wrong CPU architecture", gu="Khotu CPU architecture", hi="Galat CPU architecture"),
   cause=dict(en="The image/binary was built for another architecture (e.g. arm64 image on amd64, or vice versa).",
              gu="Image/binary bija architecture mate banyu chhe (da. arm64 image amd64 par, ke ultu).",
              hi="Image/binary dusre architecture ke liye bana hai (jaise arm64 image amd64 par, ya ulta)."),
   fix=["uname -m  # your architecture", "docker buildx build --platform linux/amd64,linux/arm64 .", "Pull the tag matching your architecture"]),
 dict(id="module-not-found", pat=r"(ModuleNotFoundError|Cannot find module|No module named|command not found|executable file not found)",
   title=dict(en="Missing dependency or command", gu="Dependency ke command missing chhe", hi="Dependency ya command missing hai"),
   cause=dict(en="A package/binary the app needs is not installed in the image (or installed in a build stage that was discarded).",
              gu="App ne jota package/binary image ma install nathi (ke build stage ma hatu je discard thai gayu).",
              hi="App ko chahiye package/binary image me install nahi hai (ya build stage me tha jo discard ho gaya)."),
   fix=["Check the Dockerfile installs it in the final stage", "docker run --rm -it --entrypoint sh <image>  # look inside", "Pin dependencies (requirements.txt / package-lock.json) and rebuild"]),
 dict(id="cert-expired", pat=r"(certificate has expired|CERT_HAS_EXPIRED|x509: certificate|SSL.*certificate.*(expired|verify failed))",
   title=dict(en="TLS certificate problem", gu="TLS certificate ni problem", hi="TLS certificate ki problem"),
   cause=dict(en="The server certificate expired or is not trusted by the client (missing CA bundle in a slim image is common).",
              gu="Server certificate expire thai gayu ke client trust nathi kartu (slim image ma CA bundle missing common chhe).",
              hi="Server certificate expire ho gaya ya client trust nahi karta (slim image me CA bundle missing common hai)."),
   fix=["openssl s_client -connect <host>:443  # check expiry", "Install ca-certificates in the image", "Renew the certificate if it really expired"]),
 dict(id="db-auth", pat=r"(password authentication failed|Access denied for user|authentication failed|FATAL:.*role .* does not exist)",
   title=dict(en="Database login failed", gu="Database login fail thayu", hi="Database login fail hua"),
   cause=dict(en="Wrong DB user/password, or the DB volume was initialized earlier with different credentials (env changes do not apply to an existing volume).",
              gu="Khotu DB user/password, ke DB volume pela bija credentials thi banyu hatu (existing volume par env change lagu nathi thatu).",
              hi="Galat DB user/password, ya DB volume pehle dusre credentials se bana tha (existing volume par env change lagu nahi hota)."),
   fix=["Compare env vars in app and db service", "docker volume ls  # old volume keeps old password", "Fix credentials in DB, or remove the volume (data loss!) and re-init"]),
 dict(id="too-many-files", pat=r"(too many open files|EMFILE|ENFILE)",
   title=dict(en="Too many open files", gu="Bahu badhi files open chhe", hi="Bahut zyada files open hain"),
   cause=dict(en="The process hit its open-file limit — often a connection/file leak.",
              gu="Process open-file limit ne adi gayu — ghanivar connection/file leak hoy chhe.",
              hi="Process open-file limit tak pahunch gaya — aksar connection/file leak hota hai."),
   fix=["docker run --ulimit nofile=65535:65535 ...", "Check the app closes connections/files", "cat /proc/<pid>/limits"]),
 dict(id="config-missing", pat=r"(no such file or directory.*\.(env|ya?ml|json|conf|toml)|config file.*not found|ENOENT.*config)",
   title=dict(en="Config file not found", gu="Config file nathi malti", hi="Config file nahi mil rahi"),
   cause=dict(en="The config path inside the container does not match where the file was copied/mounted.",
              gu="Container ni andar config path, file copy/mount thai chhe te jagya sathe match nathi thato.",
              hi="Container ke andar config path, file copy/mount hui jagah se match nahi karta."),
   fix=["docker exec <c> ls -la <dir>", "Check COPY destination and WORKDIR in Dockerfile", "Check volume mount path in compose"]),
]

def explain_rules(text: str) -> list[Finding]:
    out = []
    for r in RULES:
        m = re.search(r["pat"], text, re.I)
        if m:
            line = next((l.strip() for l in text.splitlines() if re.search(r["pat"], l, re.I)), m.group(0))
            out.append(Finding(r["id"], r["title"], r["cause"], r["fix"], evidence=line[:200]))
    return out
