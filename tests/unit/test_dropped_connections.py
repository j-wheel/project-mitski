import asyncio
from types import SimpleNamespace as NS

import aiohttp
import pytest

from mitski.app import KEEPALIVE_SEC
from mitski.memory.embeddings import Embedder
from mitski.memory.rerank import Reranker


def flaky(answer, failures=1):
    calls = []

    async def ask(*args):
        calls.append(args)
        if len(calls) <= failures:
            raise aiohttp.ServerDisconnectedError()
        return answer

    return ask, calls


def test_mitski_lets_go_of_idle_connections_before_llama_server_closes_them():
    assert KEEPALIVE_SEC < 5


def test_an_embedding_on_a_dropped_connection_is_asked_again(make_cfg):
    embed = Embedder(make_cfg(MEMORY_EMBED_URL="http://embed"), lambda: None)
    embed._ask, calls = flaky([[0.6, 0.8]])
    assert asyncio.run(embed.query("my dog")) == [0.6, 0.8]
    assert len(calls) == 2 and embed.fails == 0


def test_a_second_drop_still_counts_as_a_failure(make_cfg):
    embed = Embedder(make_cfg(MEMORY_EMBED_URL="http://embed"), lambda: None)
    embed._ask, calls = flaky([[1.0]], failures=2)
    assert asyncio.run(embed.query("my dog")) is None
    assert len(calls) == 2 and embed.fails == 1


@pytest.mark.parametrize("failures", [0, 1])
def test_reranking_survives_one_dropped_connection(failures):
    rerank = Reranker(NS(RERANK_URL="http://rerank"), lambda: None)
    rerank._ask, calls = flaky(
        {"results": [{"index": 0, "relevance_score": 0.2}, {"index": 1, "relevance_score": 0.9}]}, failures
    )
    assert asyncio.run(rerank.rank("dog", ["cat", "dog"])) == [(1, 0.9), (0, 0.2)]
    assert len(calls) == failures + 1 and rerank.fails == 0
