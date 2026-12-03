"""Plugins para programas concretos. Cada módulo define NAME y ACTIONS = {"accion": funcion(params) -> dict}."""
import importlib
import pkgutil

REGISTRY = {}

for _m in pkgutil.iter_modules(__path__):
    try:
        mod = importlib.import_module(f"{__name__}.{_m.name}")
        REGISTRY[mod.NAME] = mod
    except Exception as e:  # un plugin roto no debe tumbar el agente
        print(f"Plugin {_m.name} no cargado: {e}")
