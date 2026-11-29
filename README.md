# OfflineVoiceIme External Lexicon Pack (`rime-frost` -> `OVPK-v1`)

面向 **OfflineVoiceIme（纯离线零联网语音与拼音输入法）** 的独立开源外挂词库包与零依赖离线编译器。

## 直接下载外挂词包（手机导入用）
- 前往 [**GitHub Releases 最新版本**](https://github.com/LX8t/offline-voice-ime-lexicon-pack/releases/latest) 下载 `rime-frost.ovimepack`（956,408 词，64.4 MiB）及校验文件 `rime-frost.ovimepack.sha256`。
- 在手机端打开 **OfflineVoiceIme → 设置 → 外部扩展词库 → 导入 `.ovimepack` / `.dict.yaml`**，选中刚下载的 `rime-frost.ovimepack` 即可零拷贝内存映射生效，支持随时一键切回内置词库。

## 为什么做独立仓库？
- 主输入法 App 本体严格维持 **MIT / Apache-2.0 / MPL-2.0** 合规与 **物理级零联网权限**。
- 上游 [`gaboolic/rime-frost`](https://github.com/gaboolic/rime-frost)（白霜拼音，core 精选约 95.6 万现代汉语高频词条）采用 **`GPL-3.0`** 开源协议；因此按独立可选扩展包仓库分发，由用户按需自行下载并在手机本地导入（`OfflineVoiceIme -> 设置 -> 外部扩展词库 -> 导入 .ovimepack / .dict.yaml`），随时可一键切回内置词库。

## 产出文件格式
- **`rime-frost.ovimepack`（`OVPK-v1` 只读零拷贝二进制格式）**：将 `rime-frost` 全部词条、单字/全拼索引、2~6 字简拼索引预先排序并打包，App 端通过 `FileChannel.map(READ_ONLY)` 直接内存映射挂载，冷启动近乎零解析耗时、几乎不额外占用应用堆内存。
- **`rime-frost.dict.yaml`**：同时合并导出标准纯文本 Rime 词表，通用兼容任何 Rime 引擎。

## 本地离线编译（仅需 Git + Python 3 标准库）
```powershell
# 1. 拉取固定基线提交的 gaboolic/rime-frost
.\scripts\fetch_rime_frost.ps1

# 2. 编译生成 dist\rime-frost.ovimepack、dist\rime-frost.dict.yaml 与 SHA-256 校验文件
python .\scripts\build_ovimepack.py
```

也支持合入你自己的行业或个人 `.dict.yaml`：
```powershell
python .\scripts\build_ovimepack.py --extra-dict my_domain.dict.yaml --output dist\custom-frost.ovimepack
```

## 开源许可
- 本仓库脚本与衍生构建的 `rime-frost.ovimepack` / `rime-frost.dict.yaml` 遵循 **GNU General Public License v3.0 (`LICENSE`)**。
- 词典数据上游版权与署名详见 [`THIRD_PARTY_NOTICES.md`](./THIRD_PARTY_NOTICES.md)。
