"""
UX Analysis 测试脚本：
1. 生成 100 个用户的模拟埋点事件（覆盖 30 天行为）
2. 定义一个 6 步购买漏斗
3. 调用全量 API 验证链路通畅
"""
import json
import random
import time
import uuid
import requests
from datetime import datetime, timedelta

BASE_URL = "http://127.0.0.1:8000"

PAGES = ["首页", "分类", "搜索结果", "商品详情", "购物车", "结算", "订单详情", "个人中心", "登录"]
EVENT_TYPES = ["page_view", "click", "input", "scroll", "stay", "leave", "error"]
DEVICES = ["iOS", "Android", "iOS", "Android", "iOS"]
USER_GROUPS = ["normal", "vip", "new_user"]


def _ts(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def generate_user_events(user_idx: int, base_dt: datetime):
    events = []
    user_id = f"user_{user_idx:04d}"
    device = random.choice(DEVICES)
    user_group = "new_user" if user_idx < 30 else random.choice(USER_GROUPS)

    num_sessions = random.randint(1, 15)
    for s in range(num_sessions):
        session_id = f"sess_{user_id}_{uuid.uuid4().hex[:6]}"
        sess_offset = timedelta(
            days=random.randint(0, 29),
            hours=random.randint(8, 23),
            minutes=random.randint(0, 59),
        )
        sess_start = base_dt + sess_offset
        cur_dt = sess_start

        def add_event(etype, page=None, element_id=None, element_text=None, extra=None):
            nonlocal cur_dt
            ev = {
                "user_id": user_id,
                "session_id": session_id,
                "event_type": etype,
                "page": page,
                "element_id": element_id,
                "element_text": element_text,
                "timestamp": _ts(cur_dt),
                "extra": extra or {},
            }
            if etype == "page_view" and "device" not in ev["extra"]:
                ev["extra"].update({"device": device, "user_group": user_group})
            events.append(ev)
            cur_dt += timedelta(milliseconds=random.randint(50, 3000))
            return ev

        journey = []

        if random.random() < 0.15:
            journey = ["首页"]
        elif random.random() < 0.55:
            journey = ["首页", "商品详情", "加入购物车", "购物车", "结算", "订单详情"]
            if random.random() < 0.4:
                journey = ["首页"] + random.sample(["分类", "搜索结果"], k=1) + journey[1:]
        else:
            journey = ["首页", "分类", "商品详情"]
            if random.random() < 0.3:
                journey.append("购物车")

        last_pv_ts = None
        for i, step in enumerate(journey):
            if step == "加入购物车":
                add_event("click", "商品详情", "add_cart_btn", "加入购物车")
                if random.random() < 0.1:
                    continue
                continue
            if step == "结算":
                add_event("click", "购物车", "checkout_btn", "去结算")
                if random.random() < 0.15:
                    break
                continue
            if step == "订单详情":
                add_event("click", "结算", "submit_order", "提交订单")
                if random.random() < 0.2:
                    break
                continue

            if step == "商品详情":
                if i > 0 and journey[i - 1] == "首页":
                    add_event("click", "首页", "banner_big", "夏季新品")
                elif i > 0 and journey[i - 1] == "分类":
                    add_event("click", "分类", "cat_item_123", "手机数码")
                elif i > 0 and journey[i - 1] == "搜索结果":
                    add_event("click", "搜索结果", "product_88", "iPhone 15")

            pv = add_event("page_view", step)
            last_pv_ts = cur_dt

            if step == "结算":
                input_elem = random.choice(["address_input", "phone_input"])
                add_event("input", "结算", input_elem, "北京市朝阳区",
                          {"char_count": random.randint(3, 20), "stay_ms": random.randint(2000, 15000)})

            if step == "首页" and random.random() < 0.2:
                add_event("click", "首页", "nav_search", "搜索")

            if step == "商品详情":
                if random.random() < 0.6:
                    add_event("scroll", "商品详情", "scroll_bottom")
                if random.random() < 0.1:
                    add_event("error", "商品详情", None, None,
                              {"error_type": "api_5xx", "api_url": "/api/product/detail", "message": "500 Internal Server Error"})

            stay_ms = random.randint(2000, 30000)
            cur_dt += timedelta(milliseconds=stay_ms)
            stay_ev = add_event("stay", step, None, None, {"duration_ms": stay_ms})

        add_event("leave")

    return events


def main():
    print(f"[1/5] Generating test data for 100 users...")
    base_dt = datetime.now() - timedelta(days=1, hours=3)

    all_events = []
    for i in range(100):
        all_events.extend(generate_user_events(i, base_dt))

    random.shuffle(all_events)
    print(f"  Total events: {len(all_events)}")

    batch_size = 200
    batches = [all_events[i:i + batch_size] for i in range(0, len(all_events), batch_size)]
    print(f"[2/5] Uploading {len(batches)} batches to {BASE_URL}/api/events ...")

    for idx, batch in enumerate(batches):
        resp = requests.post(f"{BASE_URL}/api/events", json={"events": batch}, timeout=10)
        if resp.status_code != 200:
            print(f"  FAIL batch {idx}: {resp.status_code} {resp.text[:200]}")
            return
        if (idx + 1) % 5 == 0:
            print(f"  uploaded {idx + 1}/{len(batches)} batches")

    time.sleep(0.5)

    print("[3/5] Health check...")
    h = requests.get(f"{BASE_URL}/health", timeout=10).json()
    print(f"  {json.dumps(h, ensure_ascii=False)}")

    print("[4/5] Defining purchase funnel...")
    funnel_def = {
        "name": "首页到订单转化漏斗",
        "description": "经典6步购买转化",
        "steps": [
            {"event_type": "page_view", "page": "首页", "name": "打开首页"},
            {"event_type": "click", "page": "首页", "element_id": "banner_big", "name": "点击banner"},
            {"event_type": "page_view", "page": "商品详情", "name": "进入商品详情"},
            {"event_type": "click", "page": "商品详情", "element_id": "add_cart_btn", "name": "加入购物车"},
            {"event_type": "page_view", "page": "结算", "name": "进入结算页"},
            {"event_type": "page_view", "page": "订单详情", "name": "下单成功"},
        ],
    }
    resp = requests.post(f"{BASE_URL}/api/funnel/define", json=funnel_def, timeout=10)
    if resp.status_code != 200:
        print(f"  FAIL: {resp.status_code} {resp.text}")
        return
    funnel_id = resp.json()["funnel_id"]
    print(f"  funnel_id = {funnel_id}")

    start_date = (base_dt - timedelta(days=1)).strftime("%Y-%m-%d")
    end_date = datetime.now().strftime("%Y-%m-%d")

    print(f"[5/5] Querying funnel result for {start_date} ~ {end_date} ...")
    r = requests.get(f"{BASE_URL}/api/funnel/result",
                     params={"funnel_id": funnel_id,
                             "start_date": start_date,
                             "end_date": end_date},
                     timeout=30).json()

    print("=" * 60)
    print(f"Funnel: {r['name']}  (funnel_id={r['funnel_id']})")
    print(f"Total users in funnel: {r['total_users']}")
    print(f"Date range: {r['start_date']} ~ {r['end_date']}")
    print("-" * 60)
    for s in r["steps"]:
        drop_preview = ", ".join(s["drop_user_list"][:3]) if s["drop_user_list"] else "-"
        print(f"  Step {s['step_index'] + 1:>2}: {s['step_name']:<20}  "
              f"进入={s['enter_users']:>5}  转化率={s['conversion_rate']:>7.2%}  "
              f"流失={s['drop_users']:>5}  流失用户示例=[{drop_preview}]")
    print("=" * 60)

    print("\n[Bonus] Other endpoint sanity checks:")
    for path, params in [
        ("/api/stats/basic", {}),
        ("/api/path/analysis", {"start_page": "首页", "end_page": "订单详情"}),
        ("/api/stay/stats", {}),
        ("/api/stay/input", {}),
        ("/api/error/stats", {}),
        ("/api/error/alerts", {}),
    ]:
        try:
            r = requests.get(f"{BASE_URL}{path}", params=params, timeout=30)
            if r.status_code == 200:
                data = r.json()
                summary = ""
                if "event_counts" in data:
                    summary = f"total_events={data['total_events']}, users={data['unique_users']}"
                elif "top_paths" in data:
                    summary = f"total_paths={data['total_paths']}, tops={len(data['top_paths'])}"
                elif "page_stats" in data:
                    summary = f"pages={len(data['page_stats'])}"
                elif "inputs" in data:
                    summary = f"inputs={len(data['inputs'])}"
                elif "total_errors" in data:
                    summary = f"total_errors={data['total_errors']}"
                elif "alerts" in data:
                    summary = f"alerts={len(data['alerts'])}"
                print(f"  OK  {path}  {summary}")
            else:
                print(f"  ERR {path}  HTTP {r.status_code}: {r.text[:120]}")
        except Exception as e:
            print(f"  ERR {path}  {e}")

    cohort = (base_dt - timedelta(days=7)).strftime("%Y-%m-%d")
    try:
        r = requests.get(f"{BASE_URL}/api/retention/cohort",
                         params={"cohort_date": cohort}, timeout=30)
        if r.status_code == 200:
            data = r.json()
            rates = ", ".join(f"D{p['day']}={p['retention_rate']:.2%}" for p in data["retention"])
            print(f"  OK  /api/retention/cohort  cohort={cohort}, total={data['total_users']}, {rates}")
        else:
            print(f"  ERR /api/retention/cohort  {r.status_code}")
    except Exception as e:
        print(f"  ERR /api/retention/cohort  {e}")

    print("\nDone!")


if __name__ == "__main__":
    main()
