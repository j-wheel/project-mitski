import asyncio
import contextvars

from mitski.core import logs

log = logs.get("tasks")


class Background:
    def __init__(self, going_down=None):
        self._tasks = set()
        self.going_down = going_down or (lambda: False)

    def spawn(self, coro, name=None):
        task = asyncio.get_running_loop().create_task(coro, name=name, context=contextvars.Context())
        self._tasks.add(task)
        task.add_done_callback(self._finished)
        return task

    def later(self, delay, coro, name=None):
        async def run():
            await asyncio.sleep(delay)
            await coro

        return self.spawn(run(), name=name)

    def _finished(self, task):
        self._tasks.discard(task)
        if task.cancelled():
            return
        error = task.exception()
        if error is not None and self.going_down():
            log.info("background task %s stopped as she went offline (%s)", task.get_name(), type(error).__name__)
        elif error is not None:
            log.error("background task %s failed", task.get_name(), exc_info=error)

    def __len__(self):
        return len(self._tasks)

    async def cancel_all(self):
        tasks = [task for task in self._tasks if task is not asyncio.current_task()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
