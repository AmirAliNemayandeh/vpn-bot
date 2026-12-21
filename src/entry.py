from workers import WorkerEntrypoint

from app import handle_request


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return await handle_request(request, self.env)
