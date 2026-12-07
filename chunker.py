import hashlib
import os


CHUNK_SIZE = 64 * 1024


def file_chunks(path, chunk_size=CHUNK_SIZE):
    chunks = []
    full_hash = hashlib.blake2b(digest_size=20)
    with open(path, "rb") as f:
        idx = 0
        while True:
            buf = f.read(chunk_size)
            if not buf:
                break
            full_hash.update(buf)
            ch_hash = hashlib.blake2b(buf, digest_size=16).hexdigest()
            chunks.append((idx, ch_hash, len(buf)))
            idx += 1
    return full_hash.hexdigest(), chunks


def read_chunk(path, idx, chunk_size=CHUNK_SIZE):
    with open(path, "rb") as f:
        f.seek(idx * chunk_size)
        return f.read(chunk_size)


def build_manifest(root_dir):
    root = os.path.abspath(root_dir)
    manifest = []
    if not os.path.isdir(root):
        return manifest
    for cur, dirs, files in os.walk(root):
        dirs.sort()
        for fn in sorted(files):
            full = os.path.join(cur, fn)
            rel = os.path.relpath(full, root).replace("\\", "/")
            if rel.startswith(".") or rel == "sync.db":
                continue
            fhash, chunks = file_chunks(full)
            manifest.append({
                "path": rel,
                "size": os.path.getsize(full),
                "hash": fhash,
                "chunks": chunks,
            })
    return manifest


def index_local_chunks(root_dir):
    # Map chunk hash -> (abs_path, chunk_index) so already present blocks are reused instead of re-downloaded
    pool = {}
    for entry in build_manifest(root_dir):
        abs_p = os.path.join(os.path.abspath(root_dir), *entry["path"].split("/"))
        for idx, ch_hash, _sz in entry["chunks"]:
            pool.setdefault(ch_hash, (abs_p, idx))
    return pool
