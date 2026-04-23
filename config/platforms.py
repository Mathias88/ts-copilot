from pydantic_settings import BaseSettings


class PlatformSettings(BaseSettings):
    config: dict = {
        "paperclip": {
            "platform_name": "Paperclip AI",
            "platform_description": "Servidor Node.js con interfaz React que orquesta equipos de agentes de IA para gestionar negocios.",
            "platform_incident_types": "orquestación de agentes, comunicación entre agentes, ejecución de objetivos, métricas de costo, integraciones externas",
        },
        "shopify": {
            "platform_name": "Shopify",
            "platform_description": "Plataforma de ecommerce SaaS para crear y gestionar tiendas online.",
            "platform_incident_types": "pagos, storefront, webhooks, apps de terceros, APIs de Shopify",
        },
    }


platformSettings = PlatformSettings()
