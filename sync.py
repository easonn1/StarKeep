import http.client
import io
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


def request(url):
    req = urllib.request.Request(url, headers=get_headers())
    if os.getenv("STARKEEP_TOKEN"):
        req.add_unredirected_header(
            "Authorization", "Bearer " + os.environ["STARKEEP_TOKEN"]
        )
    return req


def get_headers(token: str = "") -> dict:
    headers = {
        "User-Agent": "GitHubBackupSync-Script/1.0",
        "Accept": "application/vnd.github.v3+json",
    }

    return headers


def open_url(req, timeout: int, retries: int, logger, label: str):
    retries = max(1, retries)
    for attempt in range(1, retries + 1):
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            if (
                e.code == 403
                and req.full_url.startswith("https://api.github.com/")
                and not os.getenv("STARKEEP_TOKEN")
            ):
                code, out, err = run_cmd(
                    [
                        "gh",
                        "api",
                        "--hostname",
                        "github.com",
                        req.full_url.split(".com/", 1)[1],
                    ],
                    timeout=30,
                )
                if code == 0:
                    logger.info("匿名请求受限，已通过本机 GitHub CLI 获取数据")
                    return io.BytesIO(out.encode("utf8"))
                if "HTTP 404" in err:
                    raise urllib.error.HTTPError(
                        req.full_url, 404, "Not Found", {}, None
                    ) from e
            if e.code < 500 or attempt == retries:
                raise
            logger.warning(
                f"{label}失败: HTTP {e.code}，{attempt}/{retries} 次，稍后重试"
            )
        except Exception as e:
            if attempt == retries:
                raise
            logger.warning(f"{label}失败: {e}，{attempt}/{retries} 次，稍后重试")
        time.sleep(attempt * 2)


def fetch_starred_repos(
    username: str, token: str = "", retries: int = 3, logger=None
) -> list:
    repos = []
    page = 1

    while True:
        url = (
            f"https://api.github.com/users/{username}/starred?per_page=100&page={page}"
        )
        req = request(url)
        try:
            with open_url(req, 20, retries, logger, "请求 GitHub Starred API") as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if not data:
                    break
                repos.extend(data)
                if len(data) < 100:
                    break
                page += 1
        except urllib.error.HTTPError as e:
            if logger:
                logger.error(f"获取 Starred 列表失败: HTTP {e.code} - {e.reason}")
            raise
        except Exception as e:
            if logger:
                logger.error(f"请求 GitHub API 出错: {e}")
            raise
    return repos


def run_cmd(cmd, cwd=None, timeout=120, github_ssh_over_443=True):
    kwargs = {
        "cwd": cwd,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "timeout": timeout,
        "encoding": "utf8",
        "errors": "replace",
        "shell": False,
    }
    # 注入非交互环境变量，防止 git / ssh 在后台尝试挂起等待输入
    env = os.environ.copy()
    env.pop("STARKEEP_TOKEN", None)
    env["GIT_TERMINAL_PROMPT"] = "0"
    if github_ssh_over_443:
        env["GIT_SSH_COMMAND"] = (
            "ssh -p 443 -o Hostname=ssh.github.com -o BatchMode=yes -o StrictHostKeyChecking=accept-new"
        )
    elif "GIT_SSH_COMMAND" not in env:
        env["GIT_SSH_COMMAND"] = (
            "ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new"
        )
    kwargs["env"] = env

    if sys.platform == "win32":
        # 核心修复：彻底阻止 Windows Terminal 和控制台黑框弹出
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = subprocess.SW_HIDE
        kwargs["startupinfo"] = si

    try:
        res = subprocess.run(cmd, check=False, **kwargs)
        return res.returncode, res.stdout.strip(), res.stderr.strip()
    except subprocess.TimeoutExpired:
        return -1, "", "命令执行超时"
    except (OSError, ValueError) as e:
        return -1, "", str(e)


def sync_repo(
    repo_info: dict,
    backup_dir: Path,
    prefer_ssh: bool,
    ssh_over_443: bool,
    dry_run: bool,
    logger,
) -> str:
    name = repo_info["name"]
    full_name = repo_info["full_name"]
    ssh_url = repo_info["ssh_url"]
    clone_url = repo_info["clone_url"]
    repo_path = backup_dir / name

    remote_url = ssh_url if prefer_ssh else clone_url

    # 本地不存在仓库 -> 执行 Clone
    if not repo_path.exists():
        if dry_run:
            logger.info(f"[CLONE-DRY] 待克隆: {name} <- {remote_url}")
            return "cloned_dry"

        logger.info(f"[CLONE] 本地未备份，开始克隆 {name} ({full_name}) ...")
        code, _, stderr = run_cmd(
            ["git", "clone", remote_url, str(repo_path)],
            timeout=300,
            github_ssh_over_443=ssh_over_443,
        )
        if code == 0:
            logger.info(f"[CLONE] 成功克隆 {name}")
            return "cloned"
        else:
            if prefer_ssh and remote_url != clone_url:
                logger.warning(
                    f"[CLONE] SSH 克隆失败 ({stderr})，尝试使用 HTTPS ({clone_url}) 回退..."
                )
                code, _stdout, stderr = run_cmd(
                    ["git", "clone", clone_url, str(repo_path)],
                    timeout=300,
                    github_ssh_over_443=ssh_over_443,
                )
                if code == 0:
                    logger.info(f"[CLONE] HTTPS 成功克隆 {name}")
                    return "cloned"
            logger.error(f"[CLONE] 克隆 {name} 失败: {stderr}")
            return "clone_failed"

    # 本地已存在该目录
    git_dir = repo_path / ".git"
    if not git_dir.exists():
        logger.warning(
            f"[SKIP] 目录已存在但不是 Git 仓库: {repo_path} (为保护数据跳过)"
        )
        return "skipped_not_git"

    # 检查是否有 remote
    code, remotes, _ = run_cmd(
        ["git", "-C", str(repo_path), "remote"],
        timeout=15,
        github_ssh_over_443=ssh_over_443,
    )
    if code != 0 or not remotes:
        logger.warning(f"[SKIP] 仓库未配置任何远程源 (remote): {repo_path}")
        return "skipped_no_remote"

    # 检查工作区是否干净
    code, status_out, _ = run_cmd(
        ["git", "-C", str(repo_path), "status", "--porcelain"],
        timeout=15,
        github_ssh_over_443=ssh_over_443,
    )
    is_dirty = code != 0 or bool(status_out.strip())

    if dry_run:
        logger.info(f"[CHECK-DRY] 仓库存在: {name} (本地有修改={is_dirty})")
        return "checked_dry"

    # 执行 fetch 更新远程分支索引
    code, _, fetch_err = run_cmd(
        ["git", "-C", str(repo_path), "fetch", "origin"],
        timeout=120,
        github_ssh_over_443=ssh_over_443,
    )
    if code != 0:
        logger.warning(f"[FETCH] 拉取远程分支信息失败: {name} - {fetch_err}")
        return "fetch_failed"

    if is_dirty:
        logger.warning(
            f"[DIRTY] {name} 本地存在未提交修改或未跟踪文件，已拉取远程索引，跳过 pull 以免冲突"
        )
        return "skipped_dirty"

    code, upstream, _ = run_cmd(
        ["git", "-C", str(repo_path), "rev-parse", "--symbolic-full-name", "@{u}"]
    )
    if code or not upstream.startswith("refs/remotes/origin/"):
        logger.warning("跳过非 origin 上游 %s", name)
        return "skipped_upstream"
    # 检查上游分支落后提交数
    code, rev_out, _ = run_cmd(
        ["git", "-C", str(repo_path), "rev-list", "--count", "HEAD..@{u}"],
        timeout=15,
        github_ssh_over_443=ssh_over_443,
    )
    if code != 0:
        return "skipped_upstream"
    behind_count = (
        int(rev_out.strip()) if code == 0 and rev_out.strip().isdigit() else 0
    )

    if behind_count == 0:
        logger.info(f"[OK] {name} 代码已是最新 (HEAD 与上游一致)")
        return "up_to_date"
    else:
        logger.info(
            f"[UPDATE] {name} 落后上游 {behind_count} 个提交，正在快进更新 (merge --ff-only)..."
        )
        code, pull_out, pull_err = run_cmd(
            ["git", "-C", str(repo_path), "merge", "--ff-only", "@{u}"],
            timeout=120,
            github_ssh_over_443=ssh_over_443,
        )
        if code == 0:
            logger.info(f"[UPDATE] 成功更新 {name}: {pull_out}")
            return "updated"
        else:
            logger.warning(f"[UPDATE] 无法快进更新 {name}: {pull_err}")
            return "pull_failed"


def safe_filename(value: str) -> str:
    return "".join("-" if c in '<>:"/\\|?*' else c for c in value).strip(" .")


def download_file(
    url: str,
    dest_file: Path,
    expected_size: int,
    headers: dict,
    temp_dir: Path,
    retries: int,
    logger,
    label: str,
) -> bool:
    if (
        dest_file.exists()
        and dest_file.stat().st_size > 0
        and (not expected_size or dest_file.stat().st_size == expected_size)
    ):
        logger.info(f"[{label}] 文件已存在且完整: {dest_file.name}")
        return True

    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_file = temp_dir / f"{uuid.uuid4().hex}.part"
    for attempt in range(1, max(1, retries) + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with (
                urllib.request.urlopen(req, timeout=90) as response,
                open(temp_file, "xb") as output,
            ):
                expected_size = expected_size or int(
                    response.headers.get("Content-Length", 0)
                )
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
            actual_size = temp_file.stat().st_size
            if actual_size == 0 or (expected_size and actual_size != expected_size):
                raise OSError(f"文件大小异常，期望 {expected_size}，实际 {actual_size}")
            os.replace(temp_file, dest_file)
            logger.info(f"[{label}] 下载成功: {dest_file.name}")
            return True
        except (OSError, ValueError, http.client.HTTPException) as e:
            if temp_file.exists():
                temp_file.unlink()
            if attempt < max(1, retries):
                logger.warning(
                    f"[{label}] 下载失败: {dest_file.name} - {e}，{attempt}/{retries} 次，稍后重试"
                )
                time.sleep(attempt * 2)
            else:
                logger.error(f"[{label}] 下载失败: {dest_file.name} - {e}")
    return False
