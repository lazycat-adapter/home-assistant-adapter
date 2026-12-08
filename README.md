# Home Assistant 懒猫微服适配器

包名 `iamxiaoe.lzcapp.homeassistant`。跟踪 [Home Assistant Core](https://github.com/home-assistant/core/releases) 的稳定数字标签。商店基线 0.0.4 的实际 Core 版本是 2026.5.4。后续 LPK 使用上游的年、月、补丁号。支持 linux/amd64。

## 更新流程

GitHub Actions 每天 04:43 UTC（北京时间 12:43）检查上游。在 Actions → Update Home Assistant for LazyCat 可以手动运行。默认仅检查，取消勾选后共享工作流转存指定版本的 GHCR 镜像，使用懒猫官方地址打包、提交审核并发布 LPK。工作流通过 `secrets: inherit` 使用组织的 `LZC_API_TOKEN`，仓库必须在该 Secret 的授权范围内，对应开发者必须有本应用的协作者权限。仓库内状态锁记录已打包的源提交、镜像摘要和 LPK 哈希；正式送审成功后由共享工作流更新审核记录。

## 从懒猫入口登录与使用文件

通过懒猫应用域名访问时，页面、API 和网盘文件桥都需要懒猫登录。适配器沿用 host 网络，通过局域网直接访问 8123 时由 Home Assistant 自己鉴权。

新装实例先按 Home Assistant 向导创建管理员。已有用户在内置密码登录页填写原账号和密码，点「记住此账号并登录」可为当前懒猫用户保存该账号。Home Assistant 接受主密码后才会保存；启用双因素认证时仍须完成 Home Assistant 的验证码步骤。之后通过相同懒猫账号在另一浏览器打开应用，登录页会自动填充，点击原有登录按钮即可。改密后，下次在登录页输入新密码，再点「记住此账号并登录」即可更新。可随时在此页点「忘记已保存的账号」。普通登录、第三方授权客户端和直接访问 8123 均沿用原有流程。

上传文件、保存导出文件时可以选择本地或懒猫网盘；同源的备份下载链接也支持该选择器。网盘操作使用当前懒猫用户的权限。备份文件可能较大，选择网盘后需等待传输完成。

## 升级与数据

沿用商店包的应用域名、服务名、8123 路由、host 网络和原包权限声明，容器的 `/config` 始终映射至 `/lzcapp/var/homeassistant`。启动逻辑位于 `content/startup.py`，随后执行上游原本的 `/init`。已有配置文件原样使用，支持 `!include` 等写法；发现旧身份或数据库但配置丢失时停止初始化，提示从备份恢复。

全新安装仅创建基础 YAML 和空的自动化、场景、脚本配置。管理员由用户在 Home Assistant 首次设置中创建。新装默认代理配置仅信任该实例懒猫网关的地址。已有用户自定义的代理设置随配置保留。

跨月升级前备份整个应用数据目录（含 `.storage`、数据库及 WAL），并查看中间版本的[不兼容变更和恢复说明](https://www.home-assistant.io/common-tasks/container/)。需要回退时，应停机恢复与旧版相匹配的完整备份后再运行旧版。

运行启动逻辑回归测试：

```bash
python3 -B -m unittest discover -s tests -v
```

打包前还会启动与源标签和摘要对应的 Linux/amd64 容器，在临时卷中用不含 `http` 的 `!include` 用户配置做启动、重启及逐字节比较。宿主机须可运行 Docker。
