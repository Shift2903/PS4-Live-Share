# Guía de uso: PS4 Live Share para Windows

[Français](../GUIDE-UTILISATEUR.md) · [English](../en/USER-GUIDE.md) · **Español**

Esta guía es para alguien que nunca lo ha hecho. Calcula 20 minutos la primera vez.

## 1. ¿Qué es?
PS4 Live Share muestra **en tu PC la pantalla de una PS4**, en directo: 720p, 60 imágenes por segundo, con 1 a 3 segundos de retardo. La PS4 puede estar en tu casa o en casa de otra persona. Un amigo también puede mirar desde su casa.

**Lo que no hace**
- **Sin sonido** en esta versión.
- No controla la consola a distancia (no es Remote Play).
- No emite en Twitch ni en YouTube.
- **Solo funciona con una PS4 con jailbreak** (GoldHEN). Sin jailbreak, es imposible.

> **Atención.** Un jailbreak puede bloquear una consola y hacerle perder datos. Lee [RISQUES-CONSOLE.md](../RISQUES-CONSOLE.md) (en francés). No lo pruebes nunca en una consola que no sea tuya sin el permiso de su dueño.

## 2. Lo que necesitas
| | Mínimo | Probado |
|---|---|---|
| PC | Windows 10 u 11, 64 bits | Windows 10 (21H2) |
| PS4 | con jailbreak, GoldHEN con BinLoader y FTP | **solo una**: PS4 Fat, firmware 14.00, GoldHEN 2.4b18.14 |
| Red | PS4 y PC en un router (Wi-Fi o cable) | Wi-Fi 2,4 GHz para la PS4 |
| Velocidad de subida (si la consola está en otro sitio) | 6 Mb/s donde está la consola | – |

Los demás firmwares y modelos (Slim, Pro) **no están comprobados**.

## 3. Instalar la aplicación en el PC
1. Descarga `PS4LiveShare-<versión>-windows.zip` en la [página de versiones](https://github.com/Shift2903/PS4-Live-Share/releases).
2. Recomendado: clic derecho en el ZIP > **Propiedades** > marca **Desbloquear** > Aceptar. Después Windows hará menos preguntas.
3. Clic derecho en el ZIP > **Extraer todo**. Elige una carpeta, por ejemplo `Documentos`.
4. Abre la carpeta y haz doble clic en **PS4LiveShare.exe**.
5. Si Windows muestra **«Windows protegió su PC»** o **«Editor desconocido»**: pulsa *Más información* y luego *Ejecutar de todas formas* (o *Ejecutar*). Es normal: la aplicación no está firmada con un certificado de pago. Para estar seguro de tener el archivo correcto, compara su huella: `Get-FileHash PS4LiveShare-<versión>-windows.zip` en PowerShell debe dar el mismo valor que el de la página de versiones.
6. La aplicación sigue el idioma de Windows. Para cambiarlo, usa el menú de arriba a la derecha (Français, English, Español).

No se instala nada en Windows: la aplicación se queda en su carpeta. Tus ajustes van a `%LOCALAPPDATA%\PS4LiveShare`.

## 4. Preparar (una sola vez)
1. Pestaña **Directo** > **Instalar / Preparar**. La aplicación crea contraseñas al azar y los ajustes de la consola.
2. **Comprobar requisitos.** Cada línea sale en verde, naranja o rojo. Para cada línea que no esté en verde, la solución aparece debajo.

## 5. Instalar Live Share Libre en la PS4 (una sola vez)
1. En la PS4: jailbreak y luego GoldHEN. Espera **2 minutos**.
2. Instala el paquete `LiveShareLibre-01.01.pkg` con el *Package Installer* de GoldHEN (ver [libre/README.md](../../libre/README.md), en francés).

## 6. Encontrar la PS4
Pestaña **Consola**:
1. **Detectar la PS4.** La consola debe estar encendida y en el mismo router que el PC.
2. Si no encuentra nada, escribe su dirección a mano. En la PS4: *Ajustes > Red > Ver estado de la conexión > Dirección IP* (por ejemplo `192.168.1.20`).
3. **Probar la conexión.** Verás si el FTP de GoldHEN y la captura responden.

La búsqueda solo encuentra las consolas **de tu casa**. Una consola en casa de otra persona no se puede encontrar desde tu PC: es normal.

## 7. Enviar los ajustes a la consola
1. En GoldHEN, activa el **servidor FTP**.
2. Pestaña **Consola** > **Enviar los ajustes a la consola**.

Solo hay que repetirlo si cambias el retardo o los puertos, o si cambia la dirección del PC.

## 8. Ver el directo
1. PC: pestaña **Directo** > **Iniciar el directo**. El estado pasa a «Esperando a la consola».
2. PS4: abre **Live Share Libre**, espera a «Live Share est lancé», pulsa PS y lanza tu juego.
3. La imagen llega a la aplicación en unos segundos. El bitrate, las pérdidas y los espectadores aparecen a la derecha.

**La primera vez**, Windows puede pedir permiso del cortafuegos para *mediamtx*: marca **Redes privadas** y acepta. Sin eso, la imagen no puede llegar.

## 9. Si la consola está en casa de otra persona
> ⚠️ **Aún no probado en condiciones reales**: este modo solo se ha simulado en un PC. Falta la primera prueba entre dos casas.

Es el ajuste por defecto desde la 1.0.0-beta.3: la aplicación supone que la consola está en otro sitio.

1. En **tu** router, redirige el puerto **UDP 8890** hacia tu PC. Cada router es diferente: busca «redirección de puertos» en su interfaz.
2. Pestaña **Consola**: **Crear la carpeta para la consola**. La aplicación encuentra sola la dirección de Internet de tu router (puedes cambiarla, o poner un nombre DNS, en la pestaña **Ajustes**).
3. Envía esa carpeta **en privado** a la persona que tiene la PS4: contiene las contraseñas del directo.
4. Sigue `LEEME.txt` (o `A-LIRE.txt`, `READ-ME.txt`): con una aplicación FTP en su teléfono, pone `config.ini` en `/data/ps4-live-share` en la consola. Una sola vez.
5. Pulsa **Comprobar requisitos**: te dice si la dirección a la que apunta la consola es de verdad la tuya.
6. Con Live Share Libre 01.02, pulsa **Triángulo**: la consola muestra su dirección IP y comprueba si tu PC responde (directo iniciado, puerto redirigido). *La 01.02 aún no se ha probado en una consola real.*

No hay que configurar nada en el router de la otra casa.

## 10. Que un amigo mire
> ⚠️ **Aún no probado en condiciones reales**: este modo solo se ha simulado en un PC. Falta la primera prueba entre dos casas.

1. Pestaña **Ajustes**: marca *Hay espectadores que miran desde otro router o en 4G/5G*.
2. En tu router, redirige **TCP 8088** y **UDP + TCP 8189** hacia tu PC.
3. Pestaña **Directo** > **Enlace para un espectador**. Envía este enlace solo a tu amigo: contiene el código de acceso.
4. Lo abre en Chrome, Edge, Firefox o Safari.

Cada espectador a distancia usa unos **5 Mb/s de tu velocidad de subida**. El diagnóstico de red te dice cuántos puedes recibir. Máximo por defecto: 4.

## 11. Detener correctamente
| Lo que quieres | Cómo |
|---|---|
| Dejar de mirar | **Detener el directo**, o cierra la ventana |
| Detener el envío desde la consola | PS4: vuelve a abrir Live Share Libre y pulsa **Círculo** |
| Detener todo en la consola | PS4: **modo reposo** (el jailbreak sigue activo) |

Cerrar la ventana también detiene el servidor de vídeo: no queda nada abierto en el PC.

## 12. Problemas frecuentes
| Problema | Solución |
|---|---|
| Se queda en «Esperando a la consola» | ¿Jailbreak activo? ¿Live Share Libre abierto en la PS4? Pulsa «Comprobar requisitos» y luego pestaña Consola > Probar |
| «La dirección del PC ha cambiado» | **Preparar** y luego **Enviar los ajustes**. Para evitarlo: DHCP estático en el router |
| «Puerto ya en uso» | Hay otra copia de la aplicación (o el antiguo `Regarder-le-direct.cmd`) abierta. Ciérrala |
| La imagen se congela a menudo | Diagnóstico de red; retardo de 3 s; acerca la PS4 al router (la PS4 Fat solo tiene 2,4 GHz) |
| Imagen congelada más de 10 s y luego nada | En la PS4: modo reposo y vuelve a abrir Live Share Libre |
| Un amigo no ve nada | Faltan redirecciones, o su red bloquea el vídeo: que pruebe con 4G/5G |
| No se ve nada en la ventana | Ejecuta `PS4LiveShare.exe --navigateur`: la interfaz se abre en tu navegador |
| La consola se apaga | **Para.** Lee [RISQUES-CONSOLE.md](../RISQUES-CONSOLE.md) |

## 13. Después de un error
1. Pulsa **Detener el directo** y luego **Iniciar el directo**.
2. Si sigue sin funcionar: cierra la aplicación y vuelve a abrirla.
3. En la PS4: modo reposo, despertar, volver a abrir Live Share Libre. **No relances la captura varias veces seguidas.**
4. Para pedir ayuda: botón **Registros**, y adjunta `application-<fecha>.log` a tu mensaje. Las contraseñas nunca se escriben ahí; aun así, comprueba que no haya nada personal.

## 14. Desinstalar
1. Cierra la aplicación.
2. Borra su carpeta (la que tiene `PS4LiveShare.exe`).
3. Borra `%LOCALAPPDATA%\PS4LiveShare` (escríbelo en la barra de direcciones del Explorador).
4. Si hiciste redirecciones de puertos en tu router, quítalas.
5. En la PS4: borra la aplicación Live Share Libre, y la carpeta `/data/ps4-live-share` por FTP si quieres.
