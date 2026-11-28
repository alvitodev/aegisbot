"""Utilitas nama domain berbasis Mozilla Public Suffix List (PSL).

PSL dipakai untuk memisahkan domain terdaftar (registrable domain) dari
akhiran publik. Contoh:
    login.bca-klik.xyz      -> suffix "xyz",        registrable "bca-klik.xyz"
    abc.workers.dev         -> suffix "workers.dev" (PRIVATE / platform hosting)
    m.tokopedia.co.id       -> suffix "co.id",      registrable "tokopedia.co.id"
"""
import ipaddress
from urllib.parse import urlsplit


def normalize_host(host: str) -> str:
    host = (host or "").strip().lower().rstrip(".")
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    if "@" in host:
        host = host.rsplit("@", 1)[-1]
    if ":" in host and host.count(":") == 1:
        host = host.split(":", 1)[0]
    return host


def is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def host_from_url(url: str) -> str:
    raw = url.strip()
    if "://" not in raw:
        raw = "http://" + raw
    try:
        return normalize_host(urlsplit(raw).hostname or "")
    except ValueError:
        return ""


def match_suffix(host: str, suffixes: dict[str, str]) -> tuple[str, str]:
    """Kembalikan (akhiran_publik_terpanjang, section). Section ICANN/PRIVATE/''."""
    labels = host.split(".")
    for i in range(len(labels)):
        cand = ".".join(labels[i:])
        if cand in suffixes:
            return cand, suffixes[cand]
        wildcard = "*." + ".".join(labels[i + 1:]) if i + 1 < len(labels) else ""
        if wildcard and wildcard in suffixes:
            return cand, suffixes[wildcard]
    # Tanpa PSL: anggap label terakhir sebagai akhiran
    return labels[-1], ""


def split_domain(host: str, suffixes: dict[str, str]) -> dict:
    """Pecah host menjadi bagian-bagian yang dibutuhkan analisis.

    - registrable : domain yang bisa didaftarkan (label + akhiran publik)
    - label       : nama merek/utama tanpa akhiran (dipakai deteksi typosquatting)
    - suffix      : akhiran publik (bisa berupa platform hosting PRIVATE)
    - tld         : label paling kanan
    - subdomains  : label di kiri registrable
    """
    host = normalize_host(host)
    if not host or is_ip(host):
        return {"host": host, "registrable": host, "label": host, "suffix": "",
                "section": "", "tld": "", "subdomains": []}
    suffix, section = match_suffix(host, suffixes)
    labels = host.split(".")
    n_suffix = len(suffix.split("."))
    if len(labels) > n_suffix:
        label = labels[-n_suffix - 1]
        registrable = ".".join(labels[-n_suffix - 1:])
        subdomains = labels[: -n_suffix - 1]
    else:
        label, registrable, subdomains = host, host, []
    return {"host": host, "registrable": registrable, "label": label, "suffix": suffix,
            "section": section, "tld": labels[-1], "subdomains": subdomains}
