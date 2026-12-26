import json
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGenerationChunk

from second_brain.application.ports import EmbeddingError, EmbeddingResult


class FakeEmbedder:
    """Um eixo por palavra conhecida, para que a semelhança seja previsível."""

    def __init__(self, model="fake:hash"):
        self.model = model
        self.failing = False
        self.before_return = lambda: None
        self.calls = 0

    def vector(self, text):
        vector = [0.0] * 1024
        for word in text.lower().split():
            vector[sum(word.encode()) % 1024] += 1.0
        return vector

    def embed_documents(self, texts):
        self.calls += 1
        if self.failing:
            raise EmbeddingError("indisponível")
        self.before_return()
        return EmbeddingResult([self.vector(text) for text in texts], 10)

    def embed_query(self, text):
        return self.embed_documents([text])


class ScriptedModel(BaseChatModel):
    """Devolve uma resposta do roteiro por chamada: texto, lista de pedaços, busca ou erro."""

    script: list[Any] = []
    received: list[list[BaseMessage]] = []
    tools: list[str] = []

    @property
    def _llm_type(self):
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        assert not kwargs, "tool_choice nunca pode ser forçado"
        self.tools.extend(tool.name for tool in tools)
        return self

    def _generate(self, *args, **kwargs):
        raise NotImplementedError

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        self.received.append(list(messages))
        step = self.script[min(len(self.received), len(self.script)) - 1]
        if isinstance(step, Exception):
            raise step
        text, calls = step if isinstance(step, tuple) else (step, [])
        for piece in [text] if isinstance(text, str) else text:
            yield ChatGenerationChunk(message=AIMessageChunk(content=piece))
        usage = {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}
        yield ChatGenerationChunk(
            message=AIMessageChunk(
                content="",
                usage_metadata=usage,
                tool_call_chunks=[
                    {"name": name, "args": json.dumps(args), "id": f"call-{index}", "index": index}
                    for index, (name, args) in enumerate(calls)
                ],
            )
        )


def scripted(*steps):
    return ScriptedModel(script=list(steps), received=[], tools=[])


def search_call(query="pgvector", text="", **args):
    return (text, [("search_diary", {"query": query, **args})])
