// tmp/create-r1-5486.js — R1 fill for 5486-python-ux
// 基于 tmp/solo-check-feishu.js canonical pattern，但修改范围用「模块内多文件」
const fs = require('fs');
const path = require('path');
const https = require('https');
const { execFileSync } = require('child_process');

const FOLDER = '5486-python-ux';
const ROUND = 1;
const DOMAIN = '数据分析与可视化';
const COMMIT_SHA = '416b382827ed35d3b623854c00ef230985e171d7';
const GITHUB_URL = 'https://github.com/Xgood1118/solocoder-5486-python-ux';

const APP_ID = 'cli_a95fb8c174785cc9';
const APP_SECRET = 'gXVlL9GVkHPhMU90XCbwIgfpj5fMOYEK';
const APP_TOKEN = 'IkR2b7p55aXzHNst41AcxvoxnVb';
const TABLE_ID = 'tbldgCbC3v0MO8pv';

function readFileSafe(p) {
  try { return fs.readFileSync(p, 'utf8'); } catch (e) { return ''; }
}

const userPrompt = readFileSafe(path.resolve(__dirname, '..', 'NEXT_PROMPT_R1.txt')).trim();

const dissatisfiedReason =
`产物不满意：
1. POST /api/events 对 timestamp 完全没做范围校验,传 -1 或 9999 年的远未来时间戳直接 OSError [Errno 22] 触发 500,按日分片还把异常值原样落盘到 events_19700101.json 这种文件长期占 bucket,客户端时钟一抖服务端就挂。
2. retention/path/stay 等分析接口收到非 YYYY-MM-DD 的日期字符串全部 500 而不是 400,funnel 接受 start_date > end_date 这种倒序输入也直接落库并按空结果返回,配置出错产品和运营根本看不出来。
3. 漏斗的 user_group 过滤 fallback 链是 user_group or is_vip or is_new_user,三个布尔 True 一律映射成 "vip",结果是新用户 is_new_user=true 被错分进 VIP 桶,VIP 漏斗转化率被新用户直接撑高;device_group 用子串匹配,iOS 这类过滤会误中 FakeiOSClient 这种 UA。
4. stay 关联 page_view 用 timestamp 升序遍历、遇到 page_view 就顶替 pending_pv,SDK 批上报乱序时(先发 stay 后发 page_view)pending_pv 永远不被消费、stay 静默丢失,正是产品提到的"input/stay 顺序乱了就算漏数据"的现场重现,duration_ms 是负数也直接进 avg/p50/p95 把统计污染掉。
5. input 事件统计里,用户点提交按钮成功提交后那条 form_stats 记录被清空、total_attempts 不递增,结果成功提交的表单反而从接口里消失只剩放弃的那批,运营想要的成功率完全看不到。`;

async function getToken() {
  return new Promise((resolve, reject) => {
    const data = JSON.stringify({ app_id: APP_ID, app_secret: APP_SECRET });
    const req = https.request({
      hostname: 'open.feishu.cn',
      path: '/open-apis/auth/v3/tenant_access_token/internal',
      method: 'POST',
      headers: { 'Content-Type': 'application/json; charset=utf-8', 'Content-Length': Buffer.byteLength(data) }
    }, res => {
      let body = '';
      res.on('data', c => body += c);
      res.on('end', () => resolve(JSON.parse(body).tenant_access_token));
    });
    req.on('error', reject);
    req.write(data);
    req.end();
  });
}

async function feishuCall(token, method, p, body) {
  return new Promise((resolve, reject) => {
    const data = body ? JSON.stringify(body) : '';
    const req = https.request({
      hostname: 'open.feishu.cn',
      path: p,
      method: method,
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json; charset=utf-8',
        ...(data ? { 'Content-Length': Buffer.byteLength(data) } : {})
      }
    }, res => {
      let b = '';
      res.on('data', c => b += c);
      res.on('end', () => resolve(JSON.parse(b)));
    });
    req.on('error', reject);
    if (data) req.write(data);
    req.end();
  });
}

(async () => {
  console.log(`\n=== Feishu R1 fill for ${FOLDER} ===`);
  const token = await getToken();
  console.log('Got token:', token.slice(0, 20) + '...');

  const fields = {
    "User Prompt": userPrompt,
    "轮次": "第一轮",
    "任务类型": "0-1代码生成",
    "业务领域": DOMAIN,
    "修改范围": "模块内多文件",
    "任务是否完成": "未完成任务",
    "产物及过程是否满意": "不满意",
    "不满意原因": dissatisfiedReason,
    "github地址": GITHUB_URL,
    "commit id": COMMIT_SHA,
    "分支/文件夹": "main",
  };

  // Search for existing record (轮次+github filter)
  const filter = {
    filter: {
      conjunction: "and",
      conditions: [
        { field_name: "github地址", operator: "contains", value: [`solocoder-${FOLDER}`] },
        { field_name: "轮次", operator: "is", value: ["第一轮"] }
      ]
    }
  };
  const searchRes = await feishuCall(token, 'POST', `/open-apis/bitable/v1/apps/${APP_TOKEN}/tables/${TABLE_ID}/records/search`, filter);

  let recordId = null;
  if (searchRes.code === 0 && searchRes.data && searchRes.data.items && searchRes.data.items.length > 0) {
    recordId = searchRes.data.items[0].record_id;
    console.log('Found existing record:', recordId, '-> update');
    const updateRes = await feishuCall(token, 'PUT', `/open-apis/bitable/v1/apps/${APP_TOKEN}/tables/${TABLE_ID}/records/${recordId}`, { fields });
    console.log('Update result code:', updateRes.code, 'msg:', updateRes.msg);
  } else {
    console.log('No existing record, creating new...');
    const createRes = await feishuCall(token, 'POST', `/open-apis/bitable/v1/apps/${APP_TOKEN}/tables/${TABLE_ID}/records`, { fields });
    console.log('Create result code:', createRes.code, 'msg:', createRes.msg);
    if (createRes.data && createRes.data.record) recordId = createRes.data.record.record_id;
  }

  console.log('Final record_id:', recordId);
  console.log('Warnings: ⚠️ Trae Session ID 字段未抓取(本环境无 CDP/无 Trae)\n⚠️ 日志轨迹字段未抓取(本环境无 CDP)\n⚠️ 截图字段未抓取(本环境无 CDP)');
})();