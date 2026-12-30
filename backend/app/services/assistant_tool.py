import json
from collections.abc import Callable, Sequence

from openai.types.chat import (
    ChatCompletionToolUnionParam,
)
from openai.types.chat.chat_completion_function_tool_param import (
    ChatCompletionFunctionToolParam,
)
from openai.types.shared_params.function_definition import FunctionDefinition

from app.models.item import Item
from app.services.assistant import AssistantManager
from app.tools.log import logger
from app.tools.time import get_datetime_from_str


def with_metadata(struct: ChatCompletionFunctionToolParam):
    """装饰器：自动获取函数名并关联自定义结构体"""

    def decorator(func):
        # 自动获得函数名字符串
        func._func_name = func.__name__
        # 自动填充需要保持一致的字段
        struct["function"]["name"] = func.__name__
        # 关联自定义结构体变量
        func._struct = struct
        return func  # 原样返回，不改变函数本身

    return decorator


# 从实际效果来看, 在工具中说明格式比在SP中说明格式效果更稳定
CreatItemTool = ChatCompletionFunctionToolParam(
    type="function",
    function=FunctionDefinition(
        name="{}",
        description="为用户创建一个待办事项",
        parameters={
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "待办事项的名称, 格式为[助手名称]:[事项主题]",
                },
                "deadline": {
                    "type": "string",
                    "format": "date-time",
                    "description": "截止时间, 格式为2006-01-02 15:04:05",
                },
                "expected_tomato": {
                    "type": "integer",
                    "description": "该待办事项预期需要的番茄钟数量, 取值范围为闭区间[1, 4]",
                    "default": 1,
                },
                "priority": {
                    "type": "string",
                    "description": "优先级，常用取值：'p0'(两天内完成)、'p1'(本周末前完成)、'p2'(下周末前完成)",
                    "default": "p1",
                    "enum": ["p0", "p1", "p2"],
                },
            },
            "required": ["name", "deadline", "expected_tomato", "priority"],
        },
    ),
)

QueryDiaryMemoryTool = ChatCompletionFunctionToolParam(
    type="function",
    function=FunctionDefinition(
        name="{}",
        description="当用户提到的事情在当前上下文以及当前的日记中不存在时, 可使用此工具查询你更早之前写的日记",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "需要查询的事件的描述"},
            },
            "required": ["query"],
        },
    ),
)

StartExerciseTool = ChatCompletionFunctionToolParam(
    type="function",
    function=FunctionDefinition(
        name="{}",
        description=(
            "当用户明确表示现在开始一项运动时, 创建进行中的运动记录. "
            "只有能从用户话语中确定运动类型时才调用; 不确定时先询问用户."
        ),
        parameters={
            "type": "object",
            "properties": {
                "activity": {
                    "type": "string",
                    "description": "根据用户话语提取的运动类型, 例如跑步、划船机、散步",
                },
            },
            "required": ["activity"],
        },
    ),
)

FinishExerciseTool = ChatCompletionFunctionToolParam(
    type="function",
    function=FunctionDefinition(
        name="{}",
        description=(
            "结束当前进行中的运动记录. 不传时间参数时使用服务器当前时间. "
            "用户提出结束时间或实际时长时, 提取其语义并通过对应参数传给工具; "
            "不要自行计算最终时长."
        ),
        parameters={
            "type": "object",
            "properties": {
                "record_id": {
                    "type": "integer",
                    "description": "进行中的运动记录 ID; 不确定时可以省略, 由服务端查找当前记录",
                },
                "ended_at": {
                    "type": "string",
                    "format": "date-time",
                    "description": "用户明确给出的结束时刻, 格式为2006-01-02 15:04:05",
                },
                "ended_minutes_ago": {
                    "type": "integer",
                    "description": "用户说“N分钟前结束”时传入N, 由服务端换算结束时间",
                },
                "duration_minutes": {
                    "type": "integer",
                    "description": "用户明确说明实际持续了N分钟时传入N, 由服务端计算结束时间和时长",
                },
                "workload": {
                    "type": "string",
                    "description": (
                        "可选。仅当用户明确说出本次运动量时原样传入，例如“2.02km”或“230次”。"
                        "不要拆分单位、换算或替用户估算；未提供时不要传，也不要主动询问。"
                    ),
                },
            },
        },
    ),
)

CorrectExerciseTool = ChatCompletionFunctionToolParam(
    type="function",
    function=FunctionDefinition(
        name="{}",
        description=(
            "修正一条已完成的运动记录的 activity、开始时间、结束时间或实际时长. "
            "用户只修正部分信息时只传对应参数, 最终时长由服务端重新计算."
        ),
        parameters={
            "type": "object",
            "properties": {
                "record_id": {"type": "integer", "description": "需要修正的运动记录 ID"},
                "activity": {"type": "string", "description": "修正后的运动类型"},
                "started_at": {
                    "type": "string",
                    "format": "date-time",
                    "description": "修正后的开始时刻, 格式为2006-01-02 15:04:05",
                },
                "ended_at": {
                    "type": "string",
                    "format": "date-time",
                    "description": "修正后的结束时刻, 格式为2006-01-02 15:04:05",
                },
                "duration_minutes": {
                    "type": "integer",
                    "description": "用户明确说明实际持续了N分钟时传入N; 与结束时刻不能同时提供",
                },
                "workload": {
                    "type": "string",
                    "description": (
                        "可选。仅当用户明确要求修正或提供运动量时原样传入，例如“2.02km”或“230次”。"
                        "不要换算或拆分单位；未提供时不传，也不要主动询问。"
                    ),
                },
            },
            "required": ["record_id"],
        },
    ),
)

RecordExerciseTool = ChatCompletionFunctionToolParam(
    type="function",
    function=FunctionDefinition(
        name="{}",
        description=(
            "用户忘记开始记录, 但事后明确说明了运动类型和时长或起止时间时, 补录一条已完成的运动记录. "
            "不能凭空推测未提供的时间信息."
        ),
        parameters={
            "type": "object",
            "properties": {
                "activity": {"type": "string", "description": "用户描述的运动类型"},
                "started_at": {
                    "type": "string",
                    "format": "date-time",
                    "description": "补录的开始时刻, 格式为2006-01-02 15:04:05",
                },
                "ended_at": {
                    "type": "string",
                    "format": "date-time",
                    "description": "补录的结束时刻, 格式为2006-01-02 15:04:05",
                },
                "duration_minutes": {
                    "type": "integer",
                    "description": "用户明确说明运动持续了N分钟时传入N; 开始、结束、时长不要同时全部提供",
                },
                "workload": {
                    "type": "string",
                    "description": (
                        "可选。仅当用户明确提供运动量时原样传入，例如“2.02km”或“230次”。"
                        "不要换算或拆分单位；未提供时不传，也不要主动询问。"
                    ),
                },
            },
            "required": ["activity"],
        },
    ),
)

RecordTomatoSessionTool = ChatCompletionFunctionToolParam(
    type="function",
    function=FunctionDefinition(
        name="{}",
        description=(
            "补录一条已经完成的番茄/专注历史记录。只有用户明确要求记录过去的专注，"
            "并且能够从用户话语和消息前的当前时间推断出标题、开始时间、结束时间时才调用；"
            "时间或标题不明确时先询问用户，不能凭空补全。只写历史记录，不会开始/结束当前番茄钟，"
            "也不会创建或修改待办事项。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "根据用户描述归纳出的活动或任务标题，最多80个字符",
                },
                "started_at": {
                    "type": "string",
                    "format": "date-time",
                    "description": "补录的开始时刻，本地时间，格式为2006-01-02 15:04:05",
                },
                "ended_at": {
                    "type": "string",
                    "format": "date-time",
                    "description": "补录的结束时刻，本地时间，格式为2006-01-02 15:04:05",
                },
            },
            "required": ["title", "started_at", "ended_at"],
        },
    ),
)

QueryExerciseTool = ChatCompletionFunctionToolParam(
    type="function",
    function=FunctionDefinition(
        name="{}",
        description="只读查询当前进行中的运动、最近若干天已完成的运动记录和合计运动时长.",
        parameters={
            "type": "object",
            "properties": {
                "days": {
                    "type": "integer",
                    "description": "查询最近多少天, 默认7天, 允许范围1到365",
                    "default": 7,
                },
            },
        },
    ),
)


class AssistantTool:
    def __init__(self, m: AssistantManager, owner: str) -> None:
        self.assistant_manager = m
        self.history_manager = m.history_manager
        self.item_manager = m.item_manager
        self.exercise_manager = m.exercise_manager
        self.owner = owner

    def collect(self) -> tuple[Sequence[ChatCompletionToolUnionParam], dict[str, Callable[[str], str]]]:
        metadata_list = []
        method_dict = {}

        # 按类定义顺序扫描类属性（Python 3.7+ 保留插入顺序）
        for name, attr in self.__class__.__dict__.items():
            if hasattr(attr, "_func_name") and hasattr(attr, "_struct"):
                func_name = attr._func_name
                struct = attr._struct
                metadata_list.append(struct)
                # 绑定到 self 的方法实例
                method_dict[func_name] = getattr(self, name)

        return metadata_list, method_dict

    @with_metadata(CreatItemTool)
    def create_item(self, arg_json: str) -> str:
        try:
            args: dict[str, str] = json.loads(arg_json)
            item = Item(
                name=args.get("name"),
                item_type="single",
                owner=self.owner,
                expected_tomato=int(args.get("expected_tomato", "1")),
                deadline=get_datetime_from_str(args.get("deadline", "")),
                priority=args.get("priority"),
            )
            self.item_manager.create(item)
            self.item_manager.db.commit()
        except Exception as e:
            logger.exception(e)
            return f"error: {e}"
        return "success"

    @with_metadata(QueryDiaryMemoryTool)
    def query_diary_memory(self, arg_json: str) -> str:
        args: dict[str, str] = json.loads(arg_json)
        query = args.get("query")
        if query is None:
            return "query is empty"

        return self.assistant_manager.query_diary_with(query, self.owner)

    @staticmethod
    def _exercise_success(data: dict) -> str:
        return json.dumps({"success": True, **data}, ensure_ascii=False)

    @staticmethod
    def _exercise_failure(message: str) -> str:
        return json.dumps({"success": False, "message": message}, ensure_ascii=False)

    @staticmethod
    def _tomato_success(record: dict) -> str:
        return json.dumps({"success": True, "record": record}, ensure_ascii=False)

    @staticmethod
    def _tomato_failure(message: str) -> str:
        return json.dumps({"success": False, "message": message}, ensure_ascii=False)

    @with_metadata(StartExerciseTool)
    def start_exercise(self, arg_json: str) -> str:
        try:
            args = json.loads(arg_json)
            record, message = self.exercise_manager.start_exercise(args.get("activity"), self.owner)
            if record is None:
                return self._exercise_failure(message)
            result = self._exercise_success({"record": self.exercise_manager.to_dict(record)})
            self.exercise_manager.db.commit()
            return result
        except Exception as e:
            self.exercise_manager.db.rollback()
            logger.exception(e)
            return self._exercise_failure(str(e))

    @with_metadata(FinishExerciseTool)
    def finish_exercise(self, arg_json: str) -> str:
        try:
            args = json.loads(arg_json)
            ended_at = self._parse_optional_datetime(args.get("ended_at"))
            record, message = self.exercise_manager.finish_exercise(
                self.owner,
                args.get("record_id"),
                ended_at=ended_at,
                ended_minutes_ago=args.get("ended_minutes_ago"),
                duration_minutes=args.get("duration_minutes"),
                workload=args.get("workload"),
            )
            if record is None:
                return self._exercise_failure(message)
            result = self._exercise_success({"record": self.exercise_manager.to_dict(record)})
            self.exercise_manager.db.commit()
            return result
        except Exception as e:
            self.exercise_manager.db.rollback()
            logger.exception(e)
            return self._exercise_failure(str(e))

    @with_metadata(CorrectExerciseTool)
    def correct_exercise(self, arg_json: str) -> str:
        try:
            args = json.loads(arg_json)
            record, message = self.exercise_manager.correct_exercise(
                self.owner,
                args.get("record_id"),
                activity=args.get("activity"),
                started_at=self._parse_optional_datetime(args.get("started_at")),
                ended_at=self._parse_optional_datetime(args.get("ended_at")),
                duration_minutes=args.get("duration_minutes"),
                workload=args.get("workload"),
            )
            if record is None:
                return self._exercise_failure(message)
            result = self._exercise_success({"record": self.exercise_manager.to_dict(record)})
            self.exercise_manager.db.commit()
            return result
        except Exception as e:
            self.exercise_manager.db.rollback()
            logger.exception(e)
            return self._exercise_failure(str(e))

    @with_metadata(RecordExerciseTool)
    def record_exercise(self, arg_json: str) -> str:
        try:
            args = json.loads(arg_json)
            record, message = self.exercise_manager.record_exercise(
                self.owner,
                args.get("activity"),
                started_at=self._parse_optional_datetime(args.get("started_at")),
                ended_at=self._parse_optional_datetime(args.get("ended_at")),
                duration_minutes=args.get("duration_minutes"),
                workload=args.get("workload"),
            )
            if record is None:
                return self._exercise_failure(message)
            result = self._exercise_success({"record": self.exercise_manager.to_dict(record)})
            self.exercise_manager.db.commit()
            return result
        except Exception as e:
            self.exercise_manager.db.rollback()
            logger.exception(e)
            return self._exercise_failure(str(e))

    @with_metadata(QueryExerciseTool)
    def query_exercise(self, arg_json: str) -> str:
        try:
            args = json.loads(arg_json) if arg_json.strip() else {}
            result, message = self.exercise_manager.query_exercise(self.owner, args.get("days", 7))
            if result is None:
                return self._exercise_failure(message)
            return self._exercise_success({"result": result})
        except Exception as e:
            logger.exception(e)
            return self._exercise_failure(str(e))

    @with_metadata(RecordTomatoSessionTool)
    def record_tomato_session(self, arg_json: str) -> str:
        manager = self.assistant_manager.tomato_record_manager
        try:
            args = json.loads(arg_json)
            title = args.get("title")
            started_at = get_datetime_from_str(args.get("started_at", ""))
            ended_at = get_datetime_from_str(args.get("ended_at", ""))
            record, message = manager.record_tomato_session(self.owner, title, started_at, ended_at)
            if record is None:
                return self._tomato_failure(message)
            manager.db.commit()
            return self._tomato_success(record)
        except Exception as exc:
            manager.db.rollback()
            logger.exception(exc)
            return self._tomato_failure(str(exc))

    @staticmethod
    def _parse_optional_datetime(value):
        if value is None or value == "":
            return None
        return get_datetime_from_str(value)
