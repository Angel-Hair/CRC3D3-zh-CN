# ildump

读取游戏程序集 IL 的小工具，用 Mono.Cecil 实现。版本适配、找 Harmony 钩子点时很有用。

## 用法

```powershell
# 列出类型/方法/字段
dotnet run --project tools\ildump -- <assembly> <typeRegex> --list

# 打印某个类型的完整 IL
dotnet run --project tools\ildump -- 'game\CRC 3D 3_Data\Managed\Assembly-CSharp.dll' '^AdvSystem\.TextAnimation$'

# 找某个成员的调用点
dotnet run --project tools\ildump -- <assembly> --calls 'KagScript::GetText'

# 找 ldstr 常量
dotnet run --project tools\ildump -- <assembly> --str '\[HF'
```

## 导出带包含类型的字符串

`code strings` 需要判断某个字面量来自 UI 类还是日志类，可用：

```powershell
dotnet run --project tools\ildump -- 'game\CRC 3D 3_Data\Managed\Assembly-CSharp.dll' --strings-out build\gen\code_context.tsv
```

输出 `类型<TAB>方法<TAB>转义后的字符串`，再用包含类型过滤出真正的 UI 文案。

`ildump.csproj` 里引用的是 `game\BepInEx\core\Mono.Cecil.dll`，所以需要先按
`game/README.md` 放好游戏目录。也可以用 `dotnet run ... --` 后第一个参数指定任意 DLL。
