from django.apps import AppConfig


class PlatformCoreConfig(AppConfig):
    name = "platform_core"
    label = "platform_core"
    verbose_name = "Platform core"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from platform_core.dispatch import commercial_port  # needs the loaded models
        from platform_core.dispatch import production_port as finished_goods
        from platform_core.dispatch import quality_port as store
        from platform_core.quality import production_port
        from platform_core.quality.services.lots import HoldGuard
        from platform_core.warehouse import ports as warehouse

        production_port.connect()
        finished_goods.connect()
        commercial_port.connect()
        store.connect()
        warehouse.connect(HoldGuard())
