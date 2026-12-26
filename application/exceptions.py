from uuid import UUID


class NotificationNotFound(Exception):
    def __init__(self, notification_id: UUID):
        super().__init__(f"Notificação {notification_id} não encontrada")
        self.notification_id = notification_id


class InvalidNotificationState(Exception):
    pass


class TemplateNotFound(Exception):
    def __init__(self, template_id: UUID):
        super().__init__(f"Template {template_id} não encontrado")
        self.template_id = template_id


class TemplateAlreadyExists(Exception):
    def __init__(self, name: str):
        super().__init__(f"Já existe um template com o nome '{name}'")
        self.name = name


class TemplateRenderError(Exception):
    pass


class DeliveryError(Exception):
    pass
