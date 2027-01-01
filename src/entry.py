from workers import WorkerEntrypoint

from app import handle_request, handle_scheduled


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return await handle_request(request, self.env)

    async def scheduled(self, controller, env=None, ctx=None):
        await handle_scheduled(self.env, str(getattr(controller, 'cron', '')))
