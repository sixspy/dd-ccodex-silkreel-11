# silkreel · 缫丝煮茧纤度封存与丝绞发运台

所属领域：**其它垂类** · 子方向：缫丝·煮茧纤度封存与丝绞发运

## 技术栈

- FastAPI + Vue 3（CDN 静态多页）+ SQLite
- 单服务 Docker，页面与 API 同端口 **13340**
- 环境变量 `SILKREEL_DB`（默认 `/data/silkreel.db`）

## 一键起栈

```bash
docker compose up -d --build
```

浏览器打开 http://localhost:13340/

## 本机开发

```bash
pip install -r requirements.txt
set SILKREEL_DB=data/silkreel.db
uvicorn app:app --reload --port 13340
pytest -q
```

## 账号

| 工号 | 口令 | 角色 |
|------|------|------|
| reeler | silk-demo | 缫丝工（可写） |
| viewer | silk-demo | 巡台（只读） |

## 主链路

茧批分拣锁定 → 煮茧场次 → 纤度曲线封存 → 落丝筒管 → 抱合/切断检 → 丝绞入库 → 出库扣绞余长

不变量：未锁定茧批禁止开煮茧；未封存纤度曲线禁止正式抱合检出证；无合格正式检禁止出库扣余长。

## silkreel-11 · 色丝对色与拼筒

色丝批号 → 对色单 → 正式拼筒台账。不变量：**色丝批号未对色禁拼筒**。

- 对色齐套闸与正式拼筒写入同一数据库事务（甲路径），失败则正式区不增行。
- 对色单号与拼筒主键同窗，缺单禁拼；子班只核本批对色单（跨批顶替拒绝）。
- 争用键「对色拼筒锁」：单条 UPSERT 原子抢占，并发双成须红（至多一方成功）。
- 拼筒页读模型与闸口同源：未对色批显示「未对色·禁拼」，禁止刷成可拼假绿。
- 落败请求只记痕迹不写正式行，并另抄日志事件「未对色却拼筒」与锁名「对色拼筒锁」。

回归测试：`tests/sr_f11_color_join.py`（甲：未对色仍增正式拼筒须红）、
`tests/sr_f11_mirage_join.py`（乙页：未对色刷成可拼假绿须红）、
`tests/sr_f11_race_color.py`（争用：锁双成须红）。
并发双请求脚本：`python tests/race_sr_f11_color.py`（退出码 0=锁口径正确）。

外置纤度仪（`denier_stub`）与煮茧槽温（`bath_stub`）为空桩，须在「外设空桩」页联机后方可开场或纤度仪写点。