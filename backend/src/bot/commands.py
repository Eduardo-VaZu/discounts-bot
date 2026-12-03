"""The commands Telegram shows in the bot's menu: the worker registers them when it starts, so
nobody has to type them in BotFather."""

from aiogram.types import BotCommand

COMMANDS = [
    BotCommand(command="categorias", description="Elegir una categoría y ver sus ofertas"),
    BotCommand(command="ofertas", description="Ofertas de una categoría: /ofertas bebidas"),
    BotCommand(command="excel", description="Las ofertas en una hoja de Excel"),
    BotCommand(command="buscar", description="Buscar un producto: /buscar televisor"),
    BotCommand(command="tiendas", description="Las tiendas que reviso"),
    BotCommand(command="temas", description="Los temas de este grupo y sus reglas"),
    BotCommand(command="tema", description="Gestionar temas (admins): /tema crear 80-99 Tecno"),
    BotCommand(command="start", description="Recibir avisos de bajadas de precio"),
    BotCommand(command="stop", description="Dejar de recibir avisos"),
]
