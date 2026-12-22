import hashlib
import json
import os
import re
import urllib.error
import uuid
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import QFile

from sync import (
    download_file,
    fetch_starred_repos,
    open_url,
    request,
    run_cmd,
    safe_filename,
    sync_repo,
)


def defaults(root):
    return {
        "root": str(root),
        "manual": [],
        "stars": [],
        "paused": [],
        "user": "",
        "git": True,
        "mode": 1,
        "auto": False,
        "time": "10:00",
        "last": "",
        "keep": 2,
        "clean": False,
        "dark": False,
        "ssh": False,
        "updated": {},
        "status": {},
    }


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def write(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_name(uuid.uuid4().hex + ".part")
    t.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    t.replace(p)


def repo(text):
    s = (
        text.strip()
        .removeprefix("https://github.com/")
        .removeprefix("git@github.com:")
        .rstrip("/")
        .removesuffix(".git")
    )
    if (
        not re.fullmatch(r"[a-zA-Z0-9-]+/[\w.-]+", s, re.ASCII)
        or s.endswith(".")
        or Path(s).is_reserved()
        or s.split("/")[-1].lower() in (".git", "tmp")
    ):
        raise ValueError("请输入有效的 GitHub 仓库，例如 octocat/Hello-World")
    return s


def unique(names):
    return list({x.lower(): x for x in names}.values())


def selected(c):
    return [x for x in unique(c["stars"] + c["manual"]) if x.lower() not in c["paused"]]


def due(c, now, previous=None):
    target = now[:10] + " " + c["time"]
    return c["auto"] and (previous or now) <= target <= now and c["last"] != now[:10]


def win(name):
    return bool(
        re.search(
            r"(?i)(?:^|[^a-z0-9]|win)(?:x64|amd64|x86_64|win64)(?![a-z0-9])", name
        )
        and not re.search(r"(?i)arm|linux|macos|darwin|android|freebsd", name)
        and name.lower().endswith((".exe", ".msi", ".msix", ".msixbundle", ".appx"))
    )


def plain(p):
    return not p.is_symlink() and not p.is_junction()


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def versions(root):
    groups = defaultdict(list)
    for p in root.glob("* Latest"):
        i = p / "release_info.json"
        if not plain(p) or not plain(i) or not i.is_file():
            continue
        try:
            j = read(i)
            r = repo(j["repo"])
            tag = j["tag"]
            stamp = datetime.fromisoformat(j["published_at"]).timestamp()
            if not tag or p.name != safe_filename(f"{r.split('/')[1]} {tag} Latest"):
                continue
            groups[r.lower()].append((stamp, p, j))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    for group in groups.values():
        group.sort(key=lambda x: x[0], reverse=True)
    return groups


def intact(p, j, verify=False):
    try:
        if j.get("pending"):
            return False
        files = [f for f in p.iterdir() if f.name != "release_info.json"]
        sizes = {a["name"]: a["size"] for a in j.get("assets", [])}
        source = safe_filename(f"{j['repo'].split('/')[1]}-{j['tag']}-source.zip")
        hashes = j.get("sha256", {})
        if hashes and set(hashes) != {f.name for f in files}:
            return False
        if verify and not hashes:
            return False
        for f in files:
            if not plain(f) or not f.is_file() or not f.stat().st_size:
                return False
            if f.name == source:
                if not zipfile.is_zipfile(f):
                    return False
            elif f.stat().st_size != sizes.get(f.name):
                return False
            if hashes and digest(f) != hashes[f.name]:
                return False
        return bool(files)
    except (OSError, TypeError, KeyError):
        return False


def old(root, keep, automatic=None):
    result = []
    if keep < 1 or not plain(root):
        return result
    for key, group in versions(root).items():
        if len(group) <= keep or (automatic and key != automatic.lower()):
            continue
        if not all(intact(p, j, bool(automatic)) for _, p, j in group[:keep]):
            continue
        result.extend(
            p
            for t, p, j in group[keep:]
            if t < group[keep - 1][0] and intact(p, j, bool(automatic))
        )
    return result


def recycle(root, keep, paths, automatic=None):
    allowed = set(old(root, keep, automatic))
    for p in paths:
        if p not in allowed or not plain(p) or p.resolve().parent != root.resolve():
            raise ValueError("目录已变化，请重新检查")
        ok = QFile.moveToTrash(str(p))
        if not ok:
            raise OSError(f"无法移入回收站：{p.name}")


def duplicates(root):
    sizes = defaultdict(list)
    hashes = defaultdict(list)
    for group in versions(root).values():
        for _, p, _ in group:
            for f in p.iterdir():
                if (
                    plain(f)
                    and f.is_file()
                    and f.name != "release_info.json"
                    and f.stat().st_size
                ):
                    sizes[f.stat().st_size].append(f)
    for fs in sizes.values():
        if len(fs) > 1:
            for f in fs:
                hashes[digest(f)].append(f)
    return [fs for fs in hashes.values() if len(fs) > 1]


def size(p):
    if not plain(p):
        return 0
    total = 0
    for base, dirs, files in os.walk(p):
        dirs[:] = [d for d in dirs if plain(Path(base) / d)]
        for f in files:
            try:
                total += os.stat(os.path.join(base, f), follow_symlinks=False).st_size
            except OSError:
                pass
    return total


def origin(p):
    conf = p / ".git/config"
    if not plain(p) or not plain(p / ".git") or not plain(conf) or not conf.is_file():
        return ""
    try:
        match = re.search(
            r'(?im)^\[remote "origin"\]\s*url\s*=\s*([^\s]+)',
            conf.read_text(encoding="utf8"),
        )
        if match and match[1].startswith(("git@github.com:", "https://github.com/")):
            return repo(match[1])
    except (OSError, ValueError):
        pass
    return ""


def inventory(root):
    data = {}
    if not root.is_dir():
        return data
    for p in root.iterdir():
        if plain(p) and (p / ".git").is_dir():
            r = origin(p)
            if r and r.split("/")[1].lower() == p.name.lower():
                data[r.lower()] = [r, "", size(p)]
    for k, group in versions(root).items():
        row = data.setdefault(k, [group[0][2]["repo"], "", 0])
        row[1] = group[0][2]["tag"]
        row[2] += sum(size(p) for _, p, _ in group)
    return data


def latest(r, log):
    try:
        with open_url(
            request(f"https://api.github.com/repos/{r}/releases/latest"),
            25,
            2,
            log,
            "查询发布",
        ) as response:
            return json.load(response)
    except urllib.error.HTTPError as ex:
        if ex.code == 404:
            with open_url(
                request(f"https://api.github.com/repos/{r}"), 25, 2, log, "确认仓库"
            ) as response:
                json.load(response)
            return None
        raise


def release(root, r, c, log, data=None):
    data = data or latest(r, log)
    if not data:
        return None
    name = r.split("/")[1]
    tag = data["tag_name"]
    p = root / safe_filename(f"{name} {tag} Latest")
    info = p / "release_info.json"
    if not plain(p) or not plain(info) or not plain(root / "tmp"):
        raise ValueError("跳过链接目录")
    previous = {}
    if p.exists() and any(p.iterdir()):
        if not info.is_file():
            raise ValueError("已有未识别的发布目录")
        previous = read(info)
        if previous["repo"].lower() != r.lower() or previous["tag"] != tag:
            raise ValueError("发布目录冲突")
    assets = [
        {
            "name": a["name"],
            "size": a["size"],
            "download_url": a["browser_download_url"],
        }
        for a in data["assets"]
        if c["mode"] == 2 or (c["mode"] == 1 and win(a["name"]))
    ]
    source = safe_filename(f"{name}-{tag}-source.zip")
    archive = f"https://github.com/{r}/archive/refs/tags/{quote(tag, safe='')}.zip"
    jobs = [(a["name"], a["download_url"], a["size"]) for a in assets] + [
        (source, archive, 0)
    ]
    if len({x[0].lower() for x in jobs}) != len(jobs):
        raise ValueError("文件重名")
    p.mkdir(exist_ok=True)
    manifest = {
        "repo": r,
        "tag": tag,
        "published_at": data["published_at"],
        "assets": assets,
        "source_zip": data["zipball_url"],
        "html_url": data.get("html_url"),
        "body": data.get("body"),
    }
    changed = not info.exists() or bool(previous.get("pending"))
    if changed:
        write(info, dict(manifest, pending=True))
    hashes = {}
    for file, url, n in jobs:
        dest = p / file
        if (
            not file
            or safe_filename(file) != file
            or file.lower() == "release_info.json"
            or dest.is_reserved()
            or not plain(dest)
            or not url.startswith(("https://github.com/", "https://api.github.com/"))
        ):
            raise ValueError("无效发布文件")
        if dest.exists() and (not dest.is_file() or (n and dest.stat().st_size != n)):
            raise ValueError("同名文件大小不一致，已保护本地文件")
        existed = dest.exists()
        changed |= not existed
        if not download_file(
            url, dest, n, {"User-Agent": "StarKeep"}, root / "tmp", 2, log, "发布"
        ):
            raise OSError("下载失败")
        if file == source and not zipfile.is_zipfile(dest):
            raise ValueError("源码 ZIP 无效")
        hashes[file] = digest(dest)
        if (
            existed
            and previous.get("sha256", {}).get(file, hashes[file]) != hashes[file]
        ):
            raise ValueError("本地文件已修改")
    if changed:
        write(info, dict(manifest, sha256=hashes))
    return changed


def stars(user, log):
    if not re.fullmatch("[a-zA-Z0-9-]+", user):
        raise ValueError("请在设置中填写 GitHub 用户名")
    return [
        repo(x["full_name"]) for x in fetch_starred_repos(user, logger=log, retries=2)
    ]


def backup(c, log, progress):
    root = Path(c["root"])
    root.mkdir(parents=True, exist_ok=True)
    if not plain(root):
        raise ValueError("请选择真实目录")
    if c["user"]:
        c["stars"] = stars(c["user"], log)
    names = selected(c)
    if not names:
        raise ValueError("没有启用的仓库，请添加仓库或同步收藏")
    if not c["git"] and not c["mode"]:
        raise ValueError("请至少启用一种备份内容")
    failed = 0
    for i, r in enumerate(names, 1):
        progress(f"{i} / {len(names)}    {r}")
        try:
            r = repo(r)
            name = r.split("/")[1]
            path = root / name
            if not plain(path) or (path.exists() and origin(path).lower() != r.lower()):
                raise ValueError("目录同名或远程源不匹配，已保护")
            updated = False
            state = "已同步"
            if c["git"]:
                if path.exists():
                    code, url, _ = run_cmd(
                        ["git", "-C", str(path), "remote", "get-url", "origin"]
                    )
                    if code or repo(url).lower() != r.lower():
                        raise ValueError("Git 来源不匹配")
                s = sync_repo(
                    {
                        "name": name,
                        "full_name": r,
                        "ssh_url": f"git@github.com:{r}.git",
                        "clone_url": f"https://github.com/{r}.git",
                    },
                    root,
                    c["ssh"],
                    True,
                    False,
                    log,
                )
                if s.endswith("failed"):
                    state = "失败"
                    log.error("%s Git 同步失败 %s", r, s)
                if s.startswith("skipped"):
                    state = "已跳过"
                updated = s in ("cloned", "updated")
            if c["mode"]:
                latest_data = latest(r, log)
                if not latest_data and not c["git"]:
                    state = "无发布"
                fresh = False
                if latest_data:
                    target = root / safe_filename(
                        f"{name} {latest_data['tag_name']} Latest"
                    )
                    new_tag = not target.exists()
                    changed = release(root, r, c, log, latest_data)
                    updated |= bool(changed)
                    fresh = changed and new_tag
                if state == "已同步" and fresh and c["clean"] and c["keep"]:
                    paths = old(root, c["keep"], r)
                    recycle(root, c["keep"], paths, r)
                    for p in paths:
                        log.info("已移入回收站 %s", p.name)
            if updated:
                c["updated"][r.lower()] = datetime.now().date().isoformat()
            if state == "失败":
                failed += 1
            c["status"][r.lower()] = state
            log.info("%s %s", r, state)
        except Exception as error:  # noqa: BLE001 - 单个仓库失败后继续备份其余仓库
            failed += 1
            c["status"][r.lower()] = "失败"
            log.error("%s 备份失败 %s", r, error)
    return failed
