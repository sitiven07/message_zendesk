"""
Carga el árbol del diagrama "Base de conocimiento nivel 1", reglas de
corrección, macros y usuarios demo. Es idempotente (update_or_create).

    python manage.py seed_support            # catálogo + reglas + macros
    python manage.py seed_support --demo     # + agentes demo (contraseña: wuala1234)

Los textos de los artículos son BORRADORES: reemplázalos con las políticas
reales desde el admin (/admin/knowledge/topic/).
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Agent
from apps.conversations.models import CannedResponse
from apps.knowledge.models import Article, Category, CorrectionRule, Topic

ORDER_FACTS = [
    {"name": "order", "operation": "getOrder", "params": {"orderId": "{order_id}"}},
    {"name": "grilla", "operation": "getGrillaManagement", "params": {"orderId": "{order_id}"}},
]

CATALOG = [
    (
        "tecnica",
        "Técnica",
        1,
        [
            (
                "fuera-del-rango",
                "Fuera del rango",
                "kb",
                [
                    (
                        "Estoy fuera del rango de la zona",
                        "Si la app te indica que estás fuera del rango, revisa: 1) que la ubicación (GPS) esté activa y en "
                        "modo alta precisión, 2) que hayas dado permiso de ubicación a la app 'siempre', y 3) que estés dentro "
                        "de la zona de cobertura asignada. Cierra y vuelve a abrir la app después de activar el GPS.",
                        "rango,zona,gps,ubicacion,fuera,cobertura zona",
                    )
                ],
            ),
            (
                "cobertura-internet",
                "Cobertura internet",
                "kb",
                [
                    (
                        "Problemas de conexión a internet",
                        "Si la app no carga o se queda 'conectando': cambia entre datos móviles y Wi-Fi, activa y desactiva el "
                        "modo avión, y verifica que tengas saldo/datos. Si el problema es de la zona, avanza a un punto con "
                        "mejor señal; la app sincroniza los cambios cuando recupera conexión.",
                        "internet,datos,wifi,señal,conexion,carga",
                    )
                ],
            ),
            (
                "celular-no-compatible",
                "Celular no compatible",
                "kb",
                [
                    (
                        "Mi celular no es compatible",
                        "La app requiere un sistema operativo actualizado y GPS. Actualiza el sistema y la app desde la tienda "
                        "oficial. Si tu equipo no permite actualizar, necesitarás un dispositivo compatible para operar.",
                        "celular,compatible,version,android,iphone,actualizar",
                    )
                ],
            ),
        ],
    ),
    (
        "operativa",
        "Operativa",
        2,
        [
            ("cancelacion-pedido", "Cancelación de pedido", "op_cancel", []),
            ("cambio-franja", "Cambio de franja horaria", "op_change_slot", []),
            ("finalizacion-pedido", "Finalización de un pedido", "op_finish", []),
        ],
    ),
    (
        "legal",
        "Legal",
        3,
        [
            (
                "no-subordinacion",
                "No hay subordinación",
                "kb",
                [
                    (
                        "Relación sin subordinación",
                        "Como wualer prestas tus servicios de forma independiente: decides cuándo conectarte y qué servicios "
                        "aceptar, sin horario impuesto ni subordinación. El detalle está en el contrato y en los términos "
                        "aceptados al registrarte.",
                        "subordinacion,contrato,independiente,horario,laboral",
                    )
                ],
            ),
            (
                "terminos-condiciones",
                "Términos y condiciones",
                "kb",
                [
                    (
                        "Términos y condiciones",
                        "Puedes consultar los términos y condiciones vigentes en la app, sección Perfil → Legal. Allí "
                        "encuentras las reglas de uso, tratamiento de datos y responsabilidades de cada parte.",
                        "terminos,condiciones,politica,datos,legal",
                    )
                ],
            ),
        ],
    ),
    (
        "financiera",
        "Financiera",
        4,
        [
            (
                "informacion-pagos",
                "Información de pagos",
                "kb",
                [
                    (
                        "¿Cómo y cuándo me pagan?",
                        "Los pagos se liquidan según los servicios finalizados en el periodo de corte. Puedes ver el detalle "
                        "de cada servicio y el estado de tu pago en la app, sección Ganancias. Verifica que tus datos "
                        "bancarios estén completos para evitar retrasos.",
                        "pago,pagos,liquidacion,ganancias,banco,corte,plata",
                    )
                ],
            ),
        ],
    ),
    (
        "informacion",
        "Información",
        5,
        [
            (
                "usuarios-interesados",
                "Usuarios interesados",
                "kb",
                [
                    (
                        "Quiero ser wualer",
                        "¡Qué bueno que quieras unirte! Necesitas documento de identidad, celular compatible y, para "
                        "motorizados, licencia y documentos del vehículo al día. Regístrate desde la app y te contactaremos "
                        "para completar el proceso.",
                        "registro,unirme,trabajar,interesado,requisitos,motorizado,alistador",
                    )
                ],
            ),
        ],
    ),
]

# (topic_code, priority, name, conditions, action, operation, params, body, approval, message, redirect)
RULES = [
    # ---- Cancelación de pedido
    (
        "cancelacion-pedido",
        10,
        "Pedido no existe",
        [{"fact": "order", "op": "missing"}],
        "reply",
        "",
        {},
        {},
        False,
        "No encontré el pedido {order_id}. Verifica el número e inténtalo de nuevo.",
        "",
    ),
    (
        "cancelacion-pedido",
        20,
        "Pedido ya cerrado",
        [{"fact": "order.status", "op": "in", "value": ["delivered", "finished", "cancelled"]}],
        "reply",
        "",
        {},
        {},
        False,
        "El pedido {order_id} ya está en estado «{order.status}», por eso no se puede cancelar.",
        "",
    ),
    (
        "cancelacion-pedido",
        30,
        "Gestión del wualer en grilla → validar",
        [{"fact": "grilla.managed_by_wualer", "op": "eq", "value": True}],
        "api",
        "cancelOrder",
        {"orderId": "{order_id}"},
        {"reason": "Soporte caso #{conversation_id} (validado por agente)"},
        True,
        "Listo ✅ Cancelamos el pedido {order_id} después de validarlo con el wualer.",
        "",
    ),
    (
        "cancelacion-pedido",
        100,
        "Cancelación automática",
        [],
        "api",
        "cancelOrder",
        {"orderId": "{order_id}"},
        {"reason": "Soporte caso #{conversation_id}"},
        False,
        "Listo ✅ El pedido {order_id} fue cancelado.",
        "",
    ),
    # ---- Cambio de franja horaria
    (
        "cambio-franja",
        10,
        "Pedido no existe",
        [{"fact": "order", "op": "missing"}],
        "reply",
        "",
        {},
        {},
        False,
        "No encontré el pedido {order_id}. Verifica el número e inténtalo de nuevo.",
        "",
    ),
    (
        "cambio-franja",
        20,
        "Misma franja",
        [{"fact": "order.slot", "op": "eq", "value": "{slot}"}],
        "reply",
        "",
        {},
        {},
        False,
        "El pedido {order_id} ya está en esa franja; no fue necesario cambiarlo.",
        "",
    ),
    (
        "cambio-franja",
        30,
        "Gestión del wualer en grilla → validar",
        [{"fact": "grilla.managed_by_wualer", "op": "eq", "value": True}],
        "api",
        "changeOrderSlot",
        {"orderId": "{order_id}"},
        {"slot": "{slot}"},
        True,
        "Listo ✅ Movimos el pedido {order_id} a la nueva franja después de validarlo con el wualer.",
        "",
    ),
    (
        "cambio-franja",
        100,
        "Cambio automático",
        [],
        "api",
        "changeOrderSlot",
        {"orderId": "{order_id}"},
        {"slot": "{slot}"},
        False,
        "Listo ✅ Movimos el pedido {order_id} a la nueva franja.",
        "",
    ),
    # ---- Finalización de un pedido
    (
        "finalizacion-pedido",
        10,
        "Pedido no existe",
        [{"fact": "order", "op": "missing"}],
        "reply",
        "",
        {},
        {},
        False,
        "No encontré el pedido {order_id}. Verifica el número e inténtalo de nuevo.",
        "",
    ),
    (
        "finalizacion-pedido",
        20,
        "Novedad técnica → Opción 1",
        [{"fact": "order.issue", "op": "eq", "value": "technical"}],
        "redirect",
        "",
        {},
        {},
        False,
        "Veo que el pedido {order_id} tiene una novedad técnica.",
        "tecnica",
    ),
    (
        "finalizacion-pedido",
        30,
        "Actualización de fechas de pedido",
        [{"fact": "order.dates_outdated", "op": "eq", "value": True}],
        "api",
        "updateOrderDates",
        {"orderId": "{order_id}"},
        {},
        False,
        "Listo ✅ Actualicé las fechas del pedido {order_id}; ya debería verse finalizado en la app.",
        "",
    ),
    (
        "finalizacion-pedido",
        100,
        "Actualización de estado manual",
        [],
        "api",
        "updateOrderStatus",
        {"orderId": "{order_id}"},
        {"status": "finished", "source": "support"},
        True,
        "Listo ✅ Un asesor validó y finalizó manualmente el pedido {order_id}.",
        "",
    ),
]

CANNED = [
    ("Saludo", "saludo", "¡Hola! Soy parte del equipo de soporte de Wuala, ya reviso tu caso."),
    ("Pedir número de pedido", "pedido", "¿Me compartes el número del pedido para revisarlo?"),
    ("En revisión", "revision", "Estoy validando la información con el área encargada, dame unos minutos por favor."),
    ("Cierre", "cierre", "Tu caso quedó solucionado. ¡Gracias por escribirnos! Si necesitas algo más, aquí estamos."),
]


class Command(BaseCommand):
    help = "Carga el flujo de soporte (categorías, temas, artículos, reglas) y datos demo"

    def add_arguments(self, parser):
        parser.add_argument("--demo", action="store_true", help="Crear agentes y admin de prueba")
        parser.add_argument(
            "--allow-demo-in-production",
            action="store_true",
            help="Permite --demo con DJANGO_ENV=production (NO recomendado: crea credenciales conocidas)",
        )

    @transaction.atomic
    def handle(self, *args, demo=False, allow_demo_in_production=False, **opts):
        # BR-32 / SECURITY-09: nada de credenciales por defecto en producción.
        if demo and settings.DJANGO_ENV == "production" and not allow_demo_in_production:
            raise CommandError(
                "--demo crea usuarios con contraseña conocida y está bloqueado con DJANGO_ENV=production. "
                "Usa DJANGO_ENV=local o, bajo tu responsabilidad, --allow-demo-in-production."
            )
        for code, name, number, topics in CATALOG:
            cat, _ = Category.objects.update_or_create(code=code, defaults={"name": name, "option_number": number})
            for order, (tcode, tname, handler, articles) in enumerate(topics, 1):
                topic, _ = Topic.objects.update_or_create(
                    code=tcode,
                    defaults={
                        "category": cat,
                        "name": tname,
                        "order": order,
                        "handler": handler,
                        "facts": ORDER_FACTS if handler != "kb" else [],
                    },
                )
                for title, body, keywords in articles:
                    Article.objects.update_or_create(
                        topic=topic, title=title, defaults={"body": body, "keywords": keywords}
                    )

        for tcode, prio, name, conds, action, op, params, body, approval, msg, redirect in RULES:
            CorrectionRule.objects.update_or_create(
                topic=Topic.objects.get(code=tcode),
                name=name,
                defaults={
                    "priority": prio,
                    "conditions": conds,
                    "action": action,
                    "operation_id": op,
                    "params": params,
                    "body": body,
                    "requires_approval": approval,
                    "customer_message": msg,
                    "redirect_category": redirect,
                },
            )
        for title, shortcut, body in CANNED:
            CannedResponse.objects.update_or_create(shortcut=shortcut, defaults={"title": title, "body": body})

        self.stdout.write(
            self.style.SUCCESS(
                f"Catálogo: {Category.objects.count()} opciones, {Topic.objects.count()} temas, "
                f"{Article.objects.count()} artículos, {CorrectionRule.objects.count()} reglas"
            )
        )
        if demo:
            self._demo()

    def _demo(self):
        User = get_user_model()
        users = [
            ("admin", "Admin", "Wuala", True, 3, True),
            ("ana", "Ana", "Pérez", False, 3, False),
            ("carlos", "Carlos", "Gómez", False, 3, False),
            ("laura", "Laura", "Díaz", False, 2, False),
        ]
        for username, first, last, staff, level, supervisor in users:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"first_name": first, "last_name": last, "is_staff": staff, "is_superuser": staff},
            )
            if created:
                user.set_password("wuala1234")
                user.save()
            Agent.objects.update_or_create(user=user, defaults={"level": level, "is_supervisor": supervisor})
        self.stdout.write(self.style.SUCCESS("Usuarios demo: admin / ana / carlos / laura — contraseña: wuala1234"))
