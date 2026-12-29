# 开源实现核对

以下为开发时实际浅克隆的版本。在 .research 只读跟踪关键函数与测试，未将外部仓库打包发布。独立实现设计，外站题面不随站点导入。

| 来源与版本 | 阅读位置与设计取舍 | 本站验收方向 |
|---|---|---|
| [xcpc-workstation](https://github.com/lihaoze123/xcpc-workstation/tree/1a8ab0bed3a28ca4e5aa60c86ed7d2d570c5f5f2) Apache 2.0 | crates/xcpc-app/src/notes.rs 的 matches_link、select_notes_filtered，practice_bench.rs 的 practice_log_key、content_hash | 笔记按关联对象过滤，版本冲突用服务端事务，取消本机终端 |
| 同上 | crates/xcpc-judge/src/practice.rs 的 discover_sample_cases、run_cpp_samples_observed、run_cpp_stress、compute_line_diff 和同文件自然排序、无预期、缓存、错误保存测试 | 保留 ans 优先、自然排序、取消与失败证据。加合法性验证、独立角色、总预算和工具错误 |
| 同上 | snippet_verify.rs 的 compute_snippet_verify_hash_with_cxx、verify_snippet_cascade 及本地依赖变动与编译器切换测试 | 模板与依赖、环境、题例的验证状态。禁用外部验证下载 |
| 同上 | practice_bundle.rs 的 bundle_snippets_solution 与 replace_snippets_include | 按可证明的主解依赖展开并干净复编，无法确认则拒绝 |
| [icpc-workbench](https://github.com/ZF3373/icpc-workbench/tree/7b3e20555c3d0671409eab75e046d7a9f9bd91df) GPL 3 | server/src/routes/training.ts 的 mock/start、sessions/:id/retry、focus 及 training-sessions.test.ts | 以本站题目/个人题号计时、上机、交接、重练，每次训练单列 |
| 同上 | routes/today.ts、analysis/weakness.ts 的 computeWeakness、reviews/schedule.ts 的 nextStage 和 today-select、weakness-weight 测试 | 结合样本、近期证据、重复抑制，按时间与独立性选题。复习初始 1/3/7/14 天，不依赖外站记录 |
| [daily-oi](https://github.com/Linglu233/daily-oi/tree/37243c5ae23f906632f42d27a0e5cd3ea411788e) 未见根目录许可文件 | public/core.mjs 的 eligible、trainingStage、reorderPlan 和 tests/planner.test.mjs 的重排、去重、保留历史测试 | 保留固定与已完成项，按每次时间选任务，不绑定日历 |
| [ACM-ICPC-](https://github.com/Linglu233/ACM-ICPC-/tree/ba757ee8de8292621eb58bd43c8f328459bc8e8f) 未见根目录许可文件 | graph.js 的 renderGraph、changeZoom，interface.js 的 renderDetail，progress.js 的 ancestorSet、canLearn、accountMastery。未找到独立测试文件 | 保留聚焦、先修与题目反查，跳学自由，以独立证据取代通过率 |
| [Hydro](https://github.com/hydro-dev/Hydro/tree/9a0945160baee53efd77dc43083cc87d2f7244a7) AGPL 3 | packages/hydrooj/src/handler/problem.ts:1115 和 service/server.ts:148–154 | 仅识别题目路由及域前缀，保留默认域与具名域差异。无其他集成 |

原站限制参考 [校站帮助](https://www.oj7.cn/wiki/help)、[校站条款](https://www.oj7.cn/wiki/about)、[CF 对象定义](https://codeforces.com/apiHelp/objects#Problem)。未经确认的读取能力按仅链接处理。

2026-12-29 在空白 Edge 会话查看[洛谷 P8218](https://www.luogu.com.cn/problem/P8218) 的实际显示。核对[洛谷用户协议](https://help.luogu.com.cn/ula/luogu)，仅由用户浏览器按需导航，不抓取、改写或分发题面。同期[Codeforces 474/B](https://codeforces.com/problemset/problem/474/B) 的本机请求得到限制跨站嵌入的验证页，柒行未核验公开可嵌入的题目，均保留原站链接。参考 MDN 的 [iframe 沙箱、来源策略与加载事件](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/iframe)、[临时凭据隔离](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/IFrame_credentialless)与[框架祖先策略](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/frame-ancestors)。实测只代表当次环境。

2026-12-29 在同一批本地资料中再核对 ACM-ICPC- 的 `canLearn`、`renderDetail`，daily-oi 的 `eligible`，以及 icpc-workbench 的 `computeWeakness`、`nextStage`。本站提供个人课程标记、独立练习证据和复习三种记录。学生随时可以跳学，先修关系只供参考，课程进度没有外站成绩依赖。

防护核对依据包括 OWASP [密码](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)、[会话](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)、[CSRF](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)、[上传](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)、[容器](https://cheatsheetseries.owasp.org/cheatsheets/Docker_Security_Cheat_Sheet.html)。实际测试证据与缺口另列，参考实现本身不构成验收。
