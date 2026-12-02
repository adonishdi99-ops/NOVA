"""L1: conversation memory stays bounded."""
import memory


def test_memory_is_capped():
    memory.forget()
    try:
        for i in range(memory.MAX_STORED + 50):
            memory.remember("user", f"m{i}")
        history = memory.recall()
        assert len(history) == memory.MAX_STORED
        assert history[-1]["content"] == f"m{memory.MAX_STORED + 49}"
    finally:
        memory.forget()
