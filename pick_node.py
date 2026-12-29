"""抽一条干净的美国住宅节点，写入 GITHUB_ENV 的 NODE_LINK。
标准：US + 住宅 + 非广播 + IPPure 系数 <= 25。失败则不写，workflow 回退到 Secret 里的 NODE_LINK。
密钥从环境变量 UR_API_KEY 读取（仓库 Secret），不打印节点链接。
"""
import json, os, subprocess, sys, time, urllib.request

KEY = os.environ.get("UR_API_KEY", "").strip()
if not KEY:
    print("[pick] UR_API_KEY not set, skip")
    sys.exit(0)

def call(method, path, data=None):
    req = urllib.request.Request(
        "https://api.bringyour.com" + path, method=method,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + KEY})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")

try:
    lst = call("GET", "/network/proxies")
    for p in lst.get("clients", []):
        cid = p.get("client_id")
        if cid:
            try:
                call("POST", "/network/remove-client", {"client_id": cid})
            except Exception:
                pass
except Exception as e:
    print("[pick] cleanup failed:", e)

for attempt in range(1, 21):
    body = {"proxy_config": {"initial_device_state": {
        "country_code": "us",
        "performance_profile": {"window_type": "quality",
                                "window_size": {"window_size_min": 1, "window_size_max": 1}}}}}
    try:
        res = call("POST", "/network/auth-client", body)
    except Exception as e:
        print(attempt, "create fail", e); time.sleep(13); continue
    if res.get("error"):
        print(attempt, "error", res["error"].get("message", res["error"])); time.sleep(13); continue
    pcr = res.get("proxy_config_result") or {}
    url = pcr.get("https_proxy_url")
    cid = res.get("client_id") or pcr.get("client_id")
    if not url:
        time.sleep(13); continue
    time.sleep(5)
    out = subprocess.run(["curl", "-s", "--max-time", "20", "-x", url,
                          "https://my.ippure.com/v1/info"],
                         capture_output=True, text=True)
    try:
        info = json.loads(out.stdout)
    except Exception:
        info = {}
    print(attempt, info.get("city"), info.get("asOrganization"),
          "fraud", info.get("fraudScore"), "res", info.get("isResidential"),
          "bcast", info.get("isBroadcast"), info.get("countryCode"))
    if (info.get("countryCode") == "US" and info.get("isResidential")
            and not info.get("isBroadcast") and (info.get("fraudScore") or 999) <= 25
):
        env_file = os.environ.get("GITHUB_ENV")
        if env_file:
            with open(env_file, "a", encoding="utf-8") as f:
                f.write(f"NODE_LINK={url}\n")
        print("[pick] picked:", info.get("city"), info.get("asOrganization"),
              "IPPure", info.get("fraudScore"))
        sys.exit(0)
    if cid:
        try:
            call("POST", "/network/remove-client", {"client_id": cid})
        except Exception:
            pass
    time.sleep(13)

print("[pick] no qualified node, fallback")
sys.exit(0)
