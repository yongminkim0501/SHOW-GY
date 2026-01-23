from pydantic import BaseModel, Field


class LangGraphState(BaseModel):
    html_list : list[dict] = Field(default=[{""}])
    query : str = Field(default="")
    main_topic : str = Field(default = "")
    input_docs_check : bool = Field(default=False)
    input_docs : str = Field(default="")

    input_check : bool = Field(default=False)
    f_word_check : bool = Field(default=False)

    action : str = Field(default="")

    redis_original_key : str = Field(default="")

    response_type : str = Field(default="")
    final_response : any

    class Config:
        arbitrary_types_allowed = True


class MainTopicState(BaseModel):
    main_topic : list[str] = Field(default_factory=list)
    query : str = Field(default = "")

    input_docs_check : bool = Field(default=False)
    input_docs : list[dict] = Field(default_factory=list)

    search_query:str = Field(default = "")

    redis_original_id: str = Field(default = "")

    class Config:
        arbitrary_types_allowed = True

class NegativeState(BaseModel):
    redis_original_id: str = Field(default = "")
    main_topic: str = Field(default = "")
    negative_sentence_list : list[dict] = Field(default_factory=list)
    # -> negative_sentence -> sentence_id : str | reason : str

    class Config:
        arbitrary_types_allowed = True

class EditState(BaseModel):
    redis_original_key: str = Field(default = "")
    negative_sentence_list : list[dict] = Field(default_factory=list)

    final_edit_response: list[dict] = Field(default_factory=list)
    class Config:
        arbitrary_types_allowed = True

class ExceptionState(BaseModel):
    exception_query: str = Field(default=str)
    input_check: bool = Field(default=True)
    f_word_check: bool = Field(default=False)
    err_msg: str = Field(default="")

    class Config:
        arbitrary_types_allowed = True