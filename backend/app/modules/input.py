from sqlmodel import SQLModel


class BusinessInput(SQLModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
