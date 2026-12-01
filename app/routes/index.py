"""Index des fichiers : état de la mise à jour (GET /index/status) et lancement d'un nouveau parcours (POST /index/refresh)."""

from app.catalog import index
from app.routes.base import BaseHandler


class IndexRoutes(BaseHandler):
    @staticmethod
    def _index_state():
        """État complet : progression du parcours en cours ou résultat du dernier, et résumé de l'index (fichiers, date)."""
        total, updated = index.summary()
        return {**index.status(), "indexed": total, "updated": updated}

    def route_index_status(self):
        self.send_json({"ok": True, **self._index_state()})

    def route_index_refresh(self):
        """Lance la mise à jour (si aucune n'est en cours) et répond tout de suite : la page suit la progression avec /index/status."""
        started = index.refresh()
        self.send_json({"ok": True, "started": started, **self._index_state()})
