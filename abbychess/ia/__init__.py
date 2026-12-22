"""Adaptadores locais para agentes e clientes compatíveis com MCP."""


class Indisponivel(Exception):
    """Servidor ou modelo indisponível, sem incluir dados do livro no erro."""
