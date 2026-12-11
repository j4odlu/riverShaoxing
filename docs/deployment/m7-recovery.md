# M7 新版本数据库、附件实际恢复

2026-12-11。本轮认证迁移及服务视频已变，重新生成包含M7真实模拟流程的完整包；不只引用M6旧恢复。源river_dev未覆盖、river_test未用于恢复，集群账号/环境/JWT密钥另行保管，不包含在源码或业务备份包。

实际命令：根 `uv run python scripts/backup_restore.py exercise --confirm-local`。新包 `.local/backups/20261211T133916Z_bc858dcc3d`，M7head9ef23b8a4d70。dump760446字节，SHA256 `0c5a0100c2b50e7cbb2515c969efb8b35bc9c8f72b4c6a8e13a4d09c8a2eb338`。所有材料只在ignored本机目录，不上传Git/远程；源码commit为当时16f96f6/dirty=true，manifest真实记录，不冒充后来最终commit。

## 恢复核对

生成全表稳定排序摘要/数量，PG一致快照dump和附件UUID清单；不可变文件复制前后SHA/大小核对。51表7739行，170附件总44622字节，含真实短MP4/PNG/PDF/技术服务/报告/发货/财务/事项文件。数据库源总数：30User、65客户、118订单、43工单、265库存流水、80发货、71业务财务来源、61收付、44服务、66实验申请、52报告。全部为明确模拟数据，不代表170个实际客户大文件。

实际先恢复独立river_restore_8afa88769f3b40b6，全部51表数量及SHA一致、170文件大小/SHA一致，2741数据/权限断言通过/0失败/0跳过；源引用、库存余额流水、财务来源/分配/收付款、15随机角色权限、5类文件允许/禁止、未发布/原始实验文件隔离均核对。具体check保存在result/verification.json，不打印凭据。

## 恢复后继续办理业务

新增 `scripts/m7_recovery_continue.py` 只允许BACKUPS内已passed的river_restore_16hex及独立attachments目录，engine再次核对目标，worker关闭，不可能借参数指向dev/test写入。独立审查直接看过脚本。登录探测会写安全限流桶，仅在恢复副本；因此全表摘要相同是登录/新业务前的恢复检查点，不说后续写入后仍全行相同。

首轮续办实际完成客户/订单/上传/确认重放/取消/越权校验后，脚本误把`ReconcileResult`对象当差异列表，错误报失败；检查API契约改为其differences字段，未改库存/财务或减少断言。失败副本及日志保留。随后从同包再次完整恢复新副本river_restore_6fe763e53c8544ad，2741断言仍全过，未重用已写入副本来冒充从零。

实际命令：

```powershell
uv run python scripts/backup_restore.py restore --confirm-local --backup-dir .local/backups/20261211T133916Z_bc858dcc3d
uv run python scripts/m7_recovery_continue.py --confirm-local --result-file .local/backups/20261211T133916Z_bc858dcc3d/river_restore_6fe763e53c8544ad/result.json
```

结果continue-result.json passed，14次API状态核对全过并执行内容/状态断言：新M7_RESTORE客户绑定原员工、销售A2×9.99订单及UTF8私有附件、确认两次恰2任务、无实绩有原因取消并取消任务；销售B订单/文件404；授权字节及恢复目录文件一致；有审计；库存differences=[]、财务总额与续办前相同。未出库订单不生成财务收入/库存。原开发库及其附件未变。

日志 `.local/m7-recovery.log`、m7-recovery-final.log、m7-recovery-continue-final.log；两个恢复库及独立目录保留，访问受控，不通配清理它们或共享.local。包可恢复不代表定时/异地/加密已执行，未测真实云容器恢复、整PG断电、完整大文件规模/RPO/RTO。重跑前按manifest及脚本保护边界评审，常规升级/停止/回滚与计划模板见m7-operations；不可只checkout旧代码却忽略新认证版本保护。
