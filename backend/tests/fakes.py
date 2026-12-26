from second_brain.llm.embeddings import EmbeddingError, EmbeddingResult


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
