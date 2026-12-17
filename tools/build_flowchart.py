"""生成《蓝原家园守望舱》全自动流程图：docs/flowchart.svg 与 docs/flowchart.html。"""
import os, html, textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, 'docs')
os.makedirs(DOCS, exist_ok=True)

NODES = [
    ('N00', '启动与载入', ['载入规则 / 游戏基线 / 玩家需求 / 台账', '跨日 → 重置每日账本'], '', '#5eead4'),
    ('N01', '设备与游戏就绪', ['ADB 在线 · 唤醒 / 解锁 · 游戏前台', '未就绪 → 重试，安全结束本轮'], '', '#5eead4'),
    ('N02', '静帧取数（OCR）', ['仅截一帧 → Windows 本地 OCR', '不录屏、不留存画面；用完即删'], '硬约束', '#fbbf24'),
    ('N03', '观察巡航', ['按屏幕文字锚点逐模块收集', '结构化字段；读不到=未知，绝不编造'], '', '#5eead4'),
    ('N04', '数据闸门', ['检查新鲜度 / 必需字段 / 跨日', '缺失 → 只跳过依赖该数据的动作'], '', '#5eead4'),
    ('G6', '装饰拦截（R6）', ['所有装饰：不制造 / 不购买 / 不摆放', '不升级 / 不交付装饰订单（全局硬闸门）'], 'R6', '#f87171'),
    ('N05', '栗栗花小铺（R2）', ['有“今天可买且之后不再出售”的种子 → 只买它们', '否则 → 按现有硬币实时最大化购买（单位种子价低优先）'], 'R2', '#fbbf24'),
    ('N06', '农田（R4）', ['收取 / 浇水 / 按品质优先播种', '耕地达上限 → 不自动修改，等待玩家需求（目标/保持）'], 'R4', '#fbbf24'),
    ('N07', '派派加工与金色料理（R3）', ['派派 → 派派粉；派派粉只做金色 = 臻品料理', '原料不足只记缺口，不降档、不挪用'], 'R3', '#fbbf24'),
    ('N08', '奇波餐桌（R3）', ['已放置 → 只添加一种耐饱且只用普通原料的食物', '已有其它食物 → 不混加，等待消耗 / 玩家处理'], 'R3', '#fbbf24'),
    ('N09', '孵化桩（R1）', ['普通蛋带闪光 / 星彩词条 → 按真实槽位·卡量·偏好排序', '普通蛋只用白绿蓝；奇波蛋幻彩→顺延；无卡不孵'], 'R1', '#fbbf24'),
    ('N10', '图腾柱（R5）', ['观察图腾放置进度', '全部放完 → 绝不自行升级，等待玩家需求'], 'R5', '#fbbf24'),
    ('N11', '工作奇波（R7）', ['已放置的工作奇波全部锁定，不擅自改动', '只执行玩家明确需求；空岗仅提示，不自动补'], 'R7', '#fbbf24'),
    ('N12', '货品出售（R8）', ['只卖当日财报中提升的物品', '玩家点名的其它高价食物 / 商品 → 按具体需求卖'], 'R8', '#fbbf24'),
    ('N13', '收尾与调度', ['写台账 / 快照，刷新离线小屏', '排下一轮：每日重置 · 作物/孵化倒计时 · 失败退避'], '', '#5eead4'),
]

RULES = [
    ('R1', '孵化：词条按真实情况调整', ['词条=闪光/星彩概率；按实际槽位、卡库存、偏好排序', '词条蛋优先生成并配最高可用普通卡（蓝→绿→白）', '普通蛋卡池=白/绿/蓝；奇波蛋幻彩优先→顺延', '无卡不孵化；槽位不足顺延，绝不使用高阶卡孵普通蛋'], 'N09'),
    ('R2', '小铺：只买今日限定，否则硬币最大化', ['主分支：available_today 且 will_not_return → 只买它们', '回退：没有这类种子 → 现有硬币按单位种子价低优先买满', '等级不足 / 售罄 / 价格未知 → 跳过并记录', '不买其它非限定种子；账本防重复'], 'N05'),
    ('R3', '派派粉只做金色；餐桌单一耐饱普通料理', ['派派 → 磨坊磨成派派粉', '派派粉只用于臻品（金色）料理，原料不足不降档', '餐桌已放置 → 只选一种耐饱且只用普通原料的食物', '已有其它食物不混加；始终保持单一类型'], 'N07 · N08'),
    ('R4', '耕地达上限按玩家需求修改', ['达到上限 → 停止任何自动变更并提示玩家', '只执行“玩家需求”中的目标数量或保持', '未达上限也只在现有耕地上作业，不自动扩张'], 'N06'),
    ('R5', '图腾放满不自行升级', ['全部图腾放置完成 → 不自动升级 / 不强化', '玩家提出升级请求后才执行该请求', '未放完同样不自动升级'], 'N10'),
    ('R6', '所有装饰都不做', ['以游戏数据 type=装饰 为准（名称含图腾的装饰也算）', '不制造 / 不购买 / 不摆放 / 不升级 / 不交付', '全局闸门：任何动作目标命中装饰即阻断'], 'G6'),
    ('R7', '已放置工作奇波不擅自改动', ['已放置岗位全部锁定：不换岗 / 不撤下 / 不重排', '空岗只提示，不自动补位', '仅执行玩家明确提出的变更'], 'N11'),
    ('R8', '只卖当日财报提升；玩家指定按需', ['默认卖出清单 = 库存中当日财报提升的物品', '非提升物品默认绝不卖', '玩家点名“还想卖 X” → 仅按该具体需求卖'], 'N12'),
]

EX = [
    ('E1', '设备/游戏未就绪', '等待重试，下轮再来；小屏告警'),
    ('E2', '未知界面 / 弹窗', '只认可安全按钮；危险弹窗取消'),
    ('E3', 'OCR 读不到', '标“未知”，跳过依赖动作，绝不盲点'),
    ('E4', '动作失败 / 无变化', '重试 ≤2 次后跳过并记录'),
    ('E5', '玩家需求闸门', '暂停该模块，其余模块继续'),
    ('E6', '数据过期', '不改变库存；等待新观察'),
]

def esc(s):
    return html.escape(str(s), quote=True)

def wrap_cjk(text, max_units):
    out, cur, units = [], '', 0.0
    for ch in text:
        u = 1.0 if ord(ch) > 0x2E80 else 0.55
        if units + u > max_units:
            out.append(cur); cur, units = '', 0.0
        cur += ch; units += u
    if cur:
        out.append(cur)
    return out

W = 1720
LEFT_X, LEFT_W = 36, 308
MID_X, MID_W = 392, 660
RIGHT_X, RIGHT_W = 1108, 576
TOP = 176
CARD_H, GAP = 102, 42
n = len(NODES)
MID_END = TOP + n * (CARD_H + GAP) - GAP
H = MID_END + 150

svg = []
svg.append(f'<svg id="flow" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Microsoft YaHei UI, Segoe UI, sans-serif">')
svg.append('<defs>')
svg.append('<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#081420"/><stop offset="1" stop-color="#0d2131"/></linearGradient>')
svg.append('<linearGradient id="card" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#13283b"/><stop offset="1" stop-color="#0f2031"/></linearGradient>')
svg.append('<marker id="arr" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#4fd1c5"/></marker>')
svg.append('<marker id="arrLoop" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#fbbf24"/></marker>')
svg.append('<filter id="glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>')
svg.append('</defs>')
svg.append(f'<rect width="{W}" height="{H}" fill="url(#bg)"/>')
svg.append('<text x="40" y="58" fill="#e6f7ff" font-size="34" font-weight="700">蓝原家园守望舱 · 全自动流程图</text>')
svg.append('<text x="42" y="92" fill="#7fa6bd" font-size="16">蓝色星原：旅谣 · 家园中枢全自动值守 ｜ 不录屏 · 不要求玩家手填实时数据 · 本地静帧 OCR · 8 条硬规则闸门</text>')
# legend
lx = 42
for label, col in [('主流程', '#5eead4'), ('R1–R8 规则闸门', '#fbbf24'), ('硬约束/硬闸门', '#f87171'), ('异常安全阀', '#93c5fd')]:
    svg.append(f'<rect x="{lx}" y="112" width="14" height="14" rx="3" fill="{col}"/>')
    svg.append(f'<text x="{lx+20}" y="125" fill="#a8c6d8" font-size="14">{esc(label)}</text>')
    lx += 150 if label != 'R1–R8 规则闸门' else 170

# column titles
svg.append(f'<text x="{LEFT_X+4}" y="{TOP-20}" fill="#93c5fd" font-size="17" font-weight="700">异常与安全阀（任何一步命中即进入）</text>')
svg.append(f'<text x="{MID_X+4}" y="{TOP-20}" fill="#5eead4" font-size="17" font-weight="700">主流程（每轮按 N00 → N13 顺序执行）</text>')
svg.append(f'<text x="{RIGHT_X+4}" y="{TOP-20}" fill="#fbbf24" font-size="17" font-weight="700">八条硬规则闸门（与主流程逐节点绑定）</text>')

# main node cards
node_y = {}
for i, (nid, title, lines, badge, accent) in enumerate(NODES):
    y = TOP + i * (CARD_H + GAP)
    node_y[nid] = y
    w = MID_W
    if nid == 'G6':
        svg.append(f'<rect x="{MID_X}" y="{y}" width="{w}" height="{CARD_H}" rx="16" fill="#2b1418" stroke="#f87171" stroke-width="2.2" filter="url(#glow)"/>')
    else:
        svg.append(f'<rect x="{MID_X}" y="{y}" width="{w}" height="{CARD_H}" rx="16" fill="url(#card)" stroke="{accent}" stroke-width="1.6"/>')
    svg.append(f'<rect x="{MID_X+16}" y="{y+18}" width="64" height="30" rx="8" fill="{accent}" opacity="0.18"/>')
    svg.append(f'<text x="{MID_X+48}" y="{y+39}" text-anchor="middle" fill="{accent}" font-size="16" font-weight="700">{esc(nid)}</text>')
    svg.append(f'<text x="{MID_X+94}" y="{y+39}" fill="#f2fbff" font-size="19" font-weight="700">{esc(title)}</text>')
    if badge:
        svg.append(f'<rect x="{MID_X+w-78}" y="{y+15}" width="62" height="26" rx="13" fill="{accent}" opacity="0.92"/>')
        svg.append(f'<text x="{MID_X+w-47}" y="{y+33}" text-anchor="middle" fill="#081420" font-size="14" font-weight="700">{esc(badge)}</text>')
    yy = y + 66
    for ln in lines:
        svg.append(f'<text x="{MID_X+30}" y="{yy}" fill="#9fc0d4" font-size="15">{esc(ln)}</text>')
        yy += 22
    if i > 0:
        svg.append(f'<line x1="{MID_X+w/2}" y1="{y-GAP+2}" x2="{MID_X+w/2}" y2="{y-4}" stroke="#4fd1c5" stroke-width="2.4" marker-end="url(#arr)"/>')

# loop arrow from N13 back to N02 (left gutter between left and mid columns)
last_y = node_y['N13'] + CARD_H
n02_y = node_y['N02']
lx = MID_X - 30
svg.append(f'<path d="M{MID_X} {last_y-30} H{lx} V{n02_y+30} H{MID_X-6}" fill="none" stroke="#fbbf24" stroke-width="2.6" stroke-dasharray="8 6" marker-end="url(#arrLoop)"/>')
svg.append(f'<g transform="translate({lx-18},{(last_y+n02_y)/2-30}) rotate(-90)"><text x="0" y="0" fill="#fbbf24" font-size="14" text-anchor="middle">下一轮：每日重置 · 倒计时 · 退避</text></g>')

# rule cards right column
ry = TOP
rule_h = {'R3': 128}
for rid, rtitle, rlines, target in RULES:
    h = rule_h.get(rid, 118)
    ty = min(node_y.get(target.split(" ")[0], ry) + 50, ry + 40)
    svg.append(f'<path d="M{MID_X+MID_W} {ty} C {RIGHT_X-60} {ty}, {RIGHT_X-40} {ry+40}, {RIGHT_X} {ry+40}" fill="none" stroke="#fbbf24" stroke-width="1.2" opacity="0.35" stroke-dasharray="5 5"/>')
    svg.append(f'<rect x="{RIGHT_X}" y="{ry}" width="{RIGHT_W}" height="{h}" rx="14" fill="#1b2433" stroke="#fbbf24" stroke-width="1.5"/>')
    svg.append(f'<polygon points="{RIGHT_X+34},{ry+22} {RIGHT_X+58},{ry+46} {RIGHT_X+34},{ry+70} {RIGHT_X+10},{ry+46}" fill="#fbbf24" opacity="0.95"/>')
    svg.append(f'<text x="{RIGHT_X+34}" y="{ry+52}" text-anchor="middle" fill="#1b1300" font-size="17" font-weight="800">{esc(rid)}</text>')
    svg.append(f'<text x="{RIGHT_X+72}" y="{ry+36}" fill="#ffe9a8" font-size="17" font-weight="700">{esc(rtitle)}</text>')
    svg.append(f'<text x="{RIGHT_X+72}" y="{ry+56}" fill="#8aa4b8" font-size="12">→ {esc(target)}</text>')
    yy = ry + 80
    for ln in rlines:
        svg.append(f'<text x="{RIGHT_X+18}" y="{yy}" fill="#b9d4e4" font-size="13">{esc(ln)}</text>')
        yy += 19
    ry += h + 26

# left exception cards
ey = TOP
for eid, etitle, edesc in EX:
    svg.append(f'<rect x="{LEFT_X}" y="{ey}" width="{LEFT_W}" height="96" rx="14" fill="#102033" stroke="#3b82f6" stroke-width="1.3"/>')
    svg.append(f'<text x="{LEFT_X+16}" y="{ey+30}" fill="#93c5fd" font-size="16" font-weight="700">{esc(eid)} · {esc(etitle)}</text>')
    yy = ey + 54
    for ln in wrap_cjk(edesc, 15)[:2]:
        svg.append(f'<text x="{LEFT_X+16}" y="{yy}" fill="#9fb9cf" font-size="13">{esc(ln)}</text>')
        yy += 19
    ey += 116
# hard constraints card
svg.append(f'<rect x="{LEFT_X}" y="{ey+6}" width="{LEFT_W}" height="122" rx="14" fill="#2a1f10" stroke="#fbbf24" stroke-width="1.4"/>')
svg.append(f'<text x="{LEFT_X+16}" y="{ey+36}" fill="#fbbf24" font-size="16" font-weight="700">硬约束（贯穿全程）</text>')
for j, ln in enumerate(['不做录屏：仅静帧 OCR，用完即删', '不要求玩家填写实时数据：状态全部自动识别', '读不到就标“未知”并跳过，不盲点', '玩家需求只填“需求”，不填实时数值']):
    svg.append(f'<text x="{LEFT_X+16}" y="{ey+62+j*22}" fill="#d9c9a2" font-size="13">{esc(ln)}</text>')

# footer
fy = H - 74
svg.append(f'<line x1="36" y1="{fy-18}" x2="{W-36}" y2="{fy-18}" stroke="#1e3a4f" stroke-width="1"/>')
svg.append(f'<text x="40" y="{fy+6}" fill="#6f93a8" font-size="13">实现映射：app/engine.py（N00–N13） · app/rules.py（R1–R8 策略） · app/parsers.py（OCR 结构化） · app/sandbox.py（演练端到端） · tests/（自动验收）</text>')
svg.append(f'<text x="40" y="{fy+30}" fill="#6f93a8" font-size="13">所有节点动作仅使用本机已有工具：ADB、Windows 内置 OCR（zh-Hans-CN）、Python 标准库 + Tkinter。小屏实时展示上述全部动态。</text>')
svg.append('</svg>')
svg_text = '\n'.join(svg)
open(os.path.join(DOCS, 'flowchart.svg'), 'w', encoding='utf-8').write(svg_text)

html_doc = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>蓝原家园守望舱 · 全自动流程图</title>
<style>
:root{--bg:#07121d;--panel:#0e1e2e;--fg:#e6f1f8;--muted:#8aa4b8;--accent:#5eead4;--gold:#fbbf24}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font-family:'Microsoft YaHei UI',sans-serif}
header{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:12px;padding:10px 16px;background:rgba(10,24,38,.92);backdrop-filter:blur(8px);border-bottom:1px solid #173249}
h1{font-size:17px;margin:0 12px 0 0;color:var(--accent)}
button{background:#163247;color:var(--fg);border:1px solid #24506c;border-radius:8px;padding:6px 12px;font:inherit;cursor:pointer}
button:hover{border-color:var(--accent);color:var(--accent)}
.hint{color:var(--muted);font-size:12px;margin-left:auto}
#stage{overflow:hidden;height:calc(100vh - 54px);cursor:grab;background:radial-gradient(1200px 600px at 20% 0%,#0e2a3b 0%,var(--bg) 70%)}
#stage.drag{cursor:grabbing}#wrap{transform-origin:0 0;display:inline-block}svg{display:block;filter:drop-shadow(0 20px 50px rgba(0,0,0,.5))}
body.light{--bg:#eef6fa;--panel:#ffffff;--fg:#102a3a;--muted:#5b778a;--accent:#0e7490;--gold:#b45309}
body.light header{background:rgba(255,255,255,.92);border-bottom-color:#cfe2ec}#stage{background:radial-gradient(1200px 600px at 20% 0%,#dff1f8 0%,var(--bg) 70%)}
</style></head><body>
<header><h1>蓝原家园守望舱 · 全自动流程图</h1>
<button id="zin">放大 ＋</button><button id="zout">缩小 －</button><button id="fit">适应窗口</button><button id="theme">深/浅色</button>
<span class="hint">滚轮缩放 · 拖拽平移 · 右上角按钮切换主题</span></header>
<div id="stage"><div id="wrap">__SVG__</div></div>
<script>
(function(){const stage=document.getElementById('stage'),wrap=document.getElementById('wrap');let s=1,x=0,y=0,drag=false,px=0,py=0;
const apply=()=>wrap.style.transform=`translate(${x}px,${y}px) scale(${s})`;
function fit(){const r=stage.getBoundingClientRect();const vb=document.querySelector('#wrap svg').viewBox.baseVal;s=Math.min(r.width/vb.width,r.height/vb.height,1);x=(r.width-vb.width*s)/2;y=8;apply()}
document.getElementById('zin').onclick=()=>{s=Math.min(3,s*1.15);apply()};
document.getElementById('zout').onclick=()=>{s=Math.max(.25,s/1.15);apply()};
document.getElementById('fit').onclick=fit;
document.getElementById('theme').onclick=()=>document.body.classList.toggle('light');
stage.addEventListener('wheel',e=>{e.preventDefault();const f=e.deltaY<0?1.1:1/1.1;s=Math.max(.25,Math.min(3,s*f));apply()},{passive:false});
stage.addEventListener('mousedown',e=>{drag=true;px=e.clientX;py=e.clientY;stage.classList.add('drag')});
window.addEventListener('mousemove',e=>{if(!drag)return;x+=e.clientX-px;y+=e.clientY-py;px=e.clientX;py=e.clientY;apply()});
window.addEventListener('mouseup',()=>{drag=false;stage.classList.remove('drag')});
fit();window.addEventListener('resize',fit);
})();
</script></body></html>'''
html_out = html_doc.replace('__SVG__', svg_text)
open(os.path.join(DOCS, 'flowchart.html'), 'w', encoding='utf-8').write(html_out)
print('flowchart.svg', len(svg_text), 'bytes; flowchart.html', len(html_out), 'bytes')