"""Download a GGUF model from Docker Hub's ai/ namespace (OCI artifact) without needing Docker.

Usage: python scripts/fetch_model.py ai/qwen3 1.7b-q4_K_M models/
       python scripts/fetch_model.py ai/qwen3 1.7b-q4_K_M models/ --list   # show layers only
"""
import json
import os
import sys
import urllib.request


def get(url, tok, accept=None):
    h = {"Authorization": f"Bearer {tok}"}
    if accept: h["Accept"] = accept
    return urllib.request.urlopen(urllib.request.Request(url, headers=h))
repo, tag, out = sys.argv[1], sys.argv[2], sys.argv[3]
tok = json.load(urllib.request.urlopen(f"https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull"))["token"]
acc = "application/vnd.oci.image.manifest.v1+json,application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.v2+json"
m = json.load(get(f"https://registry-1.docker.io/v2/{repo}/manifests/{tag}", tok, acc))
if "manifests" in m:
    m = json.load(get(f"https://registry-1.docker.io/v2/{repo}/manifests/{m['manifests'][0]['digest']}", tok, acc))
os.makedirs(out, exist_ok=True)
for l in m["layers"]:
    print(l["mediaType"], l["size"], l.get("annotations", {}))
    if len(sys.argv) > 4 and sys.argv[4] == "--list": continue
    a = l.get("annotations", {}); name = a.get("org.cncf.model.filepath") or a.get("org.opencontainers.image.title") or l["digest"].split(":")[1][:12] + "." + ("gguf" if "gguf" in l["mediaType"] else "txt")
    with get(f"https://registry-1.docker.io/v2/{repo}/blobs/{l['digest']}", tok) as r, open(os.path.join(out, name), "wb") as f:
        while chunk := r.read(1 << 20): f.write(chunk)
    print("wrote", name)
