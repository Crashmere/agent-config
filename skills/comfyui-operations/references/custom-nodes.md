# 自定义节点开发

开发新节点包时，先检查已安装 ComfyUI 的 API 以及官方 [V3 迁移指南](https://docs.comfy.org/custom-nodes/v3_migration)。支持 V3 时优先采用 V3；维护既有 V1 节点包时则保持兼容性，不要把它当作无关改动顺手迁移。

## 节点包与节点契约

每个节点包是 `custom_nodes/` 下的一个目录。`__init__.py` 暴露注册入口，节点类通常位于 `nodes.py`，可选的 `web/` 目录放置前端扩展。注册表打包使用 `pyproject.toml`；依赖声明遵循节点包受支持的 requirements 工作流。解释器选择、导入检查或依赖改动委派给 `$python-environment`，避免重复安装宿主已有的加速器栈。

最小 V3 契约示例如下：

```python
from comfy_api.latest import ComfyExtension, io


class InvertImage(io.ComfyNode):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="Example_InvertImage",
            display_name="Invert Image",
            category="example/image",
            inputs=[io.Image.Input("image")],
            outputs=[io.Image.Output()],
        )

    @classmethod
    def execute(cls, image) -> io.NodeOutput:
        return io.NodeOutput(1.0 - image)


class ExampleExtension(ComfyExtension):
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [InvertImage]


async def comfy_entrypoint() -> ExampleExtension:
    return ExampleExtension()
```

在节点包根目录定义或重新导出 `comfy_entrypoint`。输入 ID 须与 `execute` 参数名一致；返回值顺序须与输出 schema 顺序一致。已保存工作流通过 `node_id` 识别节点，因此保持 `node_id` 稳定，纯显示改名只改 `display_name`。

IMAGE 张量惯例为 `[batch, height, width, channels]` 且浮点值范围为 0..1；MASK 为 `[batch, height, width]`。LATENT 是包含 `samples` 的映射，但其空间缩放比例与通道数取决于模型家族。保留 batch 与 device 语义，不要假设所有 latent 都是图像类 H/8 张量。

常用的 V3 schema 特性包括惰性输入（lazy inputs）、`validate_inputs`、`fingerprint_inputs`、`check_lazy_status`、动态下拉（dynamic combos）、自动扩展输入（autogrow inputs）与输出节点标记。按实际操作语义选择缓存行为，不要为了绕过旧输出缓存问题而把确定性计算标记为非幂等。需要预览或保存输出时，使用已安装的 `ui.PreviewImage` 或保存辅助函数，其 `cls` 上下文会保留工作流元数据。

带有前端扩展时，暴露 `WEB_DIRECTORY` 并注册唯一命名的扩展。保持序列化后的控件值为普通 JSON 标量，确保工作流可移植。

## 验证注册与行为

语法编译只检查语法。必须在 ComfyUI 安装根目录下，使用选定的 ComfyUI 环境导入该节点包；在无关 Python 环境中导入失败不能说明节点包有缺陷。

需要时重启以加载新节点包，检查启动加载结果，并在 `/object_info` 或 `nodes show` 中确认精确的 `node_id`。构造覆盖改动行为的最小工作流并运行，必要时包含终端输出节点。仅导入成功既不能证明已注册，也不能证明能正常执行。

克隆在 `custom_nodes/` 下的仓库不一定都是节点包。将其作为节点包打包前，先核实其 V1 `NODE_CLASS_MAPPINGS` 或 V3 入口/节点列表；有些源码环境只是把研究库放在此处作可编辑安装。

## 兼容性与发布

V1 schema 使用 `INPUT_TYPES`、`RETURN_TYPES`、`FUNCTION` 与 `NODE_CLASS_MAPPINGS`；V3 使用 `define_schema`、强类型输出、`execute` 与 `ComfyExtension.get_node_list`。有意迁移时须保留旧工作流标识，或通过扩展生命周期显式注册节点替换规则。只构造替换对象而不注册不会生效。

当前元数据规范与上传步骤以官方 [注册表发布指南](https://docs.comfy.org/registry/publishing) 为准。`comfy node init` 只初始化元数据，不生成实现代码。执行经授权的发布前，审查将打包的文件、确认发布者与版本号，并确保 token 不进入 Git 与命令日志。不要假设宿主的 Python 包或未跟踪文件会随节点包一同打包。
