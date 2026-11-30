# Home Assistant 懒猫微服适配器

包名 `iamxiaoe.lzcapp.homeassistant`。跟踪 [Home Assistant Core](https://github.com/home-assistant/core/releases) 的稳定数字标签。商店基线 0.0.4 的实际 Core 版本是 2026.5.4。后续 LPK 使用上游的年、月、补丁号。支持 linux/amd64。

## 更新流程

GitHub Actions 每天 04:43 UTC（北京时间 12:43）检查上游。在 Actions → Update Home Assistant for LazyCat 可以手动运行。默认仅检查，取消勾选后共享工作流转存指定版本的 GHCR 镜像，使用懒猫官方地址打包、提交审核并发布 LPK。工作流通过 `secrets: inherit` 使用组织的 `LZC_API_TOKEN`，仓库必须在该 Secret 的授权范围内，对应开发者必须有本应用的协作者权限。仓库内状态锁记录已打包的源提交、镜像摘要和 LPK 哈希；正式送审成功后由共享工作流更新审核记录。

## 升级与数据

沿用商店包的应用域名、服务名、8123 路由、host 网络和原包权限声明，容器的 `/config` 始终映射至 `/lzcapp/var/homeassistant`。启动逻辑位于 `content/startup.py`，随后执行上游原本的 `/init`。已有配置文件原样使用，支持 `!include` 等写法；发现旧身份或数据库但配置丢失时停止初始化，提示从备份恢复。

全新安装仅创建基础 YAML 和空的自动化、场景、脚本配置。管理员由用户在 Home Assistant 首次设置中创建。新装默认代理配置仅信任该实例懒猫网关的地址。已有用户自定义的代理设置随配置保留。

跨月升级前备份整个应用数据目录（含 `.storage`、数据库及 WAL），并查看中间版本的[不兼容变更和恢复说明](https://www.home-assistant.io/common-tasks/container/)。需要回退时，应停机恢复与旧版相匹配的完整备份后再运行旧版。

运行启动逻辑回归测试：

```bash
python3 -B -m unittest discover -s tests -v
```

打包前还会启动与源标签和摘要对应的 Linux/amd64 容器，在临时卷中用不含 `http` 的 `!include` 用户配置做启动、重启及逐字节比较。宿主机须可运行 Docker。
