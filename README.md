# Surtr Alert — preserved public version

Esta versión parte del script original y conserva su comportamiento visual:
mensajes de inicio, emojis, comandos `/alert` y flujo general del plugin.

Cambios mínimos:
- corrige una referencia inválida dentro de `send_notification()`;
- elimina texto accidental de la ayuda;
- elimina la ruta personal hardcodeada del sonido;
- añade `/alert soundfile <ruta|clear>`;
- reactiva el hook de mensajes privados;
- conserva los emojis y mensajes del script original.

## Prueba rápida en WeeChat

```text
/python load surtr_alert.py
/alert
/alert test
```

Al cargar deberías volver a ver el mensaje de inicio con emoji.

Para un sonido personalizado:

```text
/alert soundfile /ruta/al/archivo.mp3
```

Para volver al sonido automático:

```text
/alert soundfile clear
```

Nota: `python -m py_compile` pasó correctamente. Los hooks de WeeChat deben probarse dentro de WeeChat.
