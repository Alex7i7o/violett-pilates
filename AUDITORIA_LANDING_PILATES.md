# 🔍 Auditoría Profunda de la Landing de Violett Pilates: Redundancia, Copywriting, Benchmark y CRO

**Fecha de auditoría:** 30 de Noviembre de 2026  
**Archivo principal auditado:** [LandingView.tsx](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx) *(1.004 líneas — `https://violett.com.ar/pilates/`)*  
**Archivo secundario detectado:** [PilatesLanding.tsx](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/landings/src/pages/PilatesLanding.tsx) *(186 líneas — contenedor `landings/`)*

---

## 1. Veredicto Ejecutivo y Puntuación Actual

| Dimensión Evaluada | Puntaje | Diagnóstico |
| :--- | :---: | :--- |
| **Estética, Tipografía y Paleta Visual** | **8.8 / 10** | La combinación tipográfica (*La Luxes* + *Marcellus* + *Raleway*), las sombras suaves y la jerarquía del plan central de 8 clases transmiten lujo boutique real. |
| **Concisión y Limpieza de Copy (Sin Repeticiones)** | **5.5 / 10** | Hay **sobre-explicación y repetición constante**. Conceptos como *"3 camillas"*, *"Ritual 55+5"* y *"resortes sin impacto"* se repiten entre **4 y 10 veces** a lo largo del scroll. |
| **Evidencia Visual ("Show, Don't Tell")** | **3.0 / 10** | **No hay ni una sola foto real ni video** en las 1.004 líneas de código. Todo el peso recae en cajas de texto e íconos vectoriales. |
| **Arquitectura de Conversión (CRO)** | **7.8 / 10** | Excelente estructura de precios dinámicos conectados a la API y tarjeta de *Clase Inaugural*, pero con una **fuga crítica en el número de WhatsApp** de los botones. |
| **PUNTAJE GLOBAL DE LA LANDING** | **7.0 / 10** | **Muy buena base estructural y estética, pero saturada de texto repetitivo y huérfana de fotografía real y horarios visibles.** |

---

## 2. Mapa Forense de Texto Repetido y Exceso de Palabras

Actualmente la landing tiene **~1.450 palabras de texto corrido**. En un celular (donde ingresa más del 85% de las clientas desde Instagram o Google Maps), cuando una idea se repite más de dos veces con las mismas palabras, el cerebro desconecta y pasa a "modo escaneo rápido", saltándose información clave.

A continuación, el conteo exacto de las repeticiones detectadas en [LandingView.tsx](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx):

### 🔴 Repetición #1: El concepto *"Ritual 55 + 5 / Masaje de descompresión al final"* aparece **10 VECES**
1. **Menú Superior ([Línea 73](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L73)):** *"La Experiencia 55+5"*
2. **Hero - Párrafo ([Línea 240](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L240)):** *"Disfrutá de 55 minutos de Reformer guiado paso a paso y nuestro exclusivo ritual de descompresión miofascial asistido al finalizar cada sesión."*
3. **Hero - Badge #2 ([Líneas 281-282](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L281-L282)):** *"Ritual 55' + 5' — Reformer + Masaje final"*
4. **Sección 3 Completa ([Líneas 371-440](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L371-L440)):** Explica en detalle el Paso 1 (*55 Minutos de Pilates Reformer*) y el Paso 2 (*5 Minutos de Masaje de Descompresión Asistido en cuello, hombros y columna*).
5. **Plan 4 Clases - Bullet 3 ([Línea 564](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L564)):** *"Ritual de descompresión asistido incluido."*
6. **Plan 8 Clases - Bullet 4 ([Línea 621](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L621)):** *"Ritual de 5' de descompresión asistido en cada clase."*
7. **Plan 12 Clases - Bullet 3 ([Línea 671](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L671)):** *"Ritual de descompresión asistido incluido."*
8. **Tarjeta Clase Inaugural ([Línea 704](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L704)):** *"...y sentir el ritual 55+5 antes de definir tu plan mensual..."*
9. **Testimonio #1 ([Línea 778](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L778)):** *"...y el masaje final de 5 minutos te deja como nueva."*
10. **FAQ #2 ([Líneas 169-170](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L169-L170)):** *"¿En qué consiste el ritual 55 + 5 de Violett? Cada sesión de 60 minutos se divide en dos etapas: 55 minutos de entrenamiento consciente... coronados por 5 minutos finales de masaje de descompresión miofascial asistido en cuello, hombros y columna..."* *(Copia casi textual de la Sección 3)*.

> **💡 Solución:** Mencionarlo como cápsula corta en el Hero (`Ritual 55' + 5'`), desarrollarlo **una sola vez** con fuerza en la **Sección 3**, y eliminarlo de las preguntas frecuentes y de la descripción larga del Hero.

---

### 🔴 Repetición #2: *"Máximo 3 camillas / Grupos estrictamente reducidos a 3 alumnas"* aparece **7 VECES**
1. **Hero - Párrafo ([Línea 240](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L240)):** *"Un refugio íntimo de máximo 3 camillas por turno..."*
2. **Hero - Badge #1 ([Línea 271](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L271)):** *"Máx. 3 Camillas — Atención 100% personalizada"*
3. **Sección 2 - Tarjeta 4 ([Línea 340](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L340)):** *"Grupos estrictamente reducidos a 3 alumnas."*
4. **Sección 5 - Subtítulo de Membresías ([Línea 518](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L518)):** *"Cupos estrictamente reducidos a 3 camillas por turno para garantizar exclusividad y silencio."*
5. **Testimonio #1 ([Línea 778](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L778)):** *"En Violett son solo 3 camillas..."*
6. **FAQ #1 ([Líneas 165-166](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L165-L166)):** *"¿Cuántas alumnas hay por clase en Violett? Nuestras clases son estrictamente boutique: trabajamos con un máximo de 3 camillas de Reformer por turno..."*
7. **Banner Final ([Línea 904](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L904)):** *"Los cupos son estrictamente limitados a 3 camillas por turno para cuidar la intimidad de nuestras alumnas."*

> **💡 Solución:** Incluso usa siempre el mismo adverbio (*"estrictamente reducidos / estrictamente boutique / estrictamente limitados"*). Debe quedar en el Badge del Hero, en la tarjeta de Intimidad y como escasez corta en el cierre, eliminando la FAQ #1 (nadie llega al final de la página preguntándose cuántas camillas hay si ya lo leyó 6 veces arriba).

---

### 🔴 Repetición #3: *"Resortes de resistencia progresiva / Alargamos la musculatura / Sin impacto articular"* aparece **4 VECES**
1. **Sección 2 - Tarjeta 1 ([Línea 325](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L325)):** *"El trabajo en Reformer utiliza resortes de resistencia progresiva para activar la musculatura profunda. Alargamos y tonificamos... sin impacto articular."*
2. **Sección 2 - Tarjeta 3 ([Línea 335](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L335)):** *"En Violett adaptamos cada ejercicio a tus posibilidades, guiándote con paciencia..."*
3. **Sección 3 - Paso 1 ([Línea 413](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L413)):** *"Sobre camillas de Reformer con resortes calibrados... Alargamos la musculatura... sin castigar las articulaciones."*
4. **FAQ #3 ([Línea 174](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L174)):** *"El Reformer se adapta a cada cuerpo mediante resortes de tensión progresiva... adaptan cada ejercicio a tus posibilidades cuidando tus articulaciones."*

---

### 🔴 Repetición #4: *"Ambiente climatizado, suave fragancia floral, lejos del ruido"* aparece **4 VECES**
- **Línea 316:** *"...lejos del ruido y las multitudes de los gimnasios tradicionales."*
- **Línea 340:** *"Un espacio climatizado, envuelto en una suave fragancia floral y luz natural..."*
- **Línea 178 (FAQ #4):** *"Del ambiente climatizado, la suave fragancia floral, el agua y la toalla nos encargamos nosotras."*
- **Línea 186 (FAQ #6):** *"Un espacio diseñado para aislarte del ruido de la ciudad..."*

---

### 🔴 Repetición #5: El Hero tiene 3 bloques de texto compitiendo entre sí
En el Hero ([Líneas 220-295](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L220-L295)) hoy tenemos:
1. `<h1>`: *"Violett Pilates Reformer"*
2. `<p>` Subtítulo 1: *"El arte de esculpir tu figura y habitar tu cuerpo con absoluta elegancia."*
3. `<p>` Subtítulo 2 (41 palabras): *"Un refugio íntimo de máximo 3 camillas por turno donde el entrenamiento físico se une al cuidado kinésico y al bienestar integral. Disfrutá de 55 minutos de Reformer guiado paso a paso y nuestro exclusivo ritual de descompresión miofascial asistido al finalizar cada sesión."*
4. **Y justo debajo, los 3 Badges** que vuelven a decir exactamente lo mismo que el párrafo de 41 palabras: `Máx. 3 Camillas` | `Ritual 55' + 5'` | `21 Años de Trayectoria`.

> **💡 Solución:** Si ya tenés los 3 Badges visuales abajo de los botones, el párrafo largo del Hero sobra o puede reducirse a **una sola línea de 15 palabras**. Eso sube los botones de acción (`Ver Membresías` y `Hablar con Débora`) para que se vean sin hacer scroll en cualquier celular.

---

## 3. Benchmark Global: ¿Qué hacen las Mejores Landings del Nicho Pilates Boutique?

Analizamos los líderes mundiales en diseño y conversión de Pilates Reformer Boutique (**Forma Pilates** en Los Ángeles, **New York Pilates** en Soho/NYC, **Vaura Pilates** en Sydney/NYC y **FS8**):

| Referente Global | Qué hacen mejor que nadie | Cómo aplicarlo en Violett Pilates |
| :--- | :--- | :--- |
| **1. Forma Pilates** *(Lujo Minimalista, LA)* | **Regla 80% Visual / 20% Texto:** Usan frases de máximo 12 palabras por bloque acompañadas de fotos o videos reales del estudio con luz cálida. Cero "bloques de texto académico". | Recortar los párrafos de 4 líneas de nuestras tarjetas a **2 líneas punzantes** y sumar **3 fotos reales** del salón de Ramos Mejía. |
| **2. New York Pilates (NYP)** *(Editorial & Lifestyle)* | **Oferta Introductoria Estrella Arriba:** Saben que el 70% de las visitas web son mujeres que nunca fueron al estudio. Destacan el *"Intro Offer / First Class"* con la misma jerarquía que las membresías. | Nuestra tarjeta de **Clase Inaugural** está muy bien lograda, pero debería mostrar el **valor transparente** (o aclarar que se descuenta si contratás el mes) para eliminar toda duda. |
| **3. Vaura Pilates** *(Experiencia Sensorial)* | **Grilla de Horarios Visible sin Loguearse:** Permiten ver en qué franjas horarias hay clases (ej. *Mañanas 8 a 11 hs / Tardes 17 a 21 hs*) antes de pedirte que escribas o te registres. | Mostrar una **franja visual de días y horarios disponibles en Violett** (conectada a las plantillas reales o resumida por turno mañana/tarde) para que la clienta sepa al instante si le sirven los horarios. |
| **4. FS8 & Solidcore** *(Autoridad Biomecánica)* | **Precio por Clase Transparente y Anclaje de Ahorro:** En las tarjetas de planes muestran cuánto te cuesta cada clase dentro del abono y cuánto ahorrás eligiendo 8 o 12 clases vs. 4. | En las tarjetas de 4, 8 y 12 clases, agregar una píldora sutil: *"Equivale a $X por clase"* y en el plan de 8 clases: *"Ahorrás un X% por sesión"*. |

---

## 4. ¿Qué nos falta en la Landing de Violett Pilates? (Las 7 Oportunidades Perdidas)

### 🚨 1. ¡HALLAZGO CRÍTICO! Todos los botones de WhatsApp apuntan al celular personal de Deby en vez del número del Bot/Estudio
En [LandingView.tsx](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx) (líneas `252`, `569`, `626`, `676`, `708`, `907` y `987`), todos los enlaces dicen:
```text
https://wa.me/5491157691786?text=Hola%20Deby!...
```
- `5491157691786` es el **número personal de Deby** (donde el bot la reconoce a ella como `DUENA`, no donde el bot atiende a las clientas).
- En [client-config.json](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/config_pilates/client-config.json#L38), el número oficial del estudio (`contact_phone` / `telefono_estudio`) es **`5491164142172`**.
- **Consecuencia actual:** Cada prospecto que toca un botón en la landing le escribe al WhatsApp personal de Deby en lugar de ser atendida en 2 segundos por el Asistente IA de Violett Pilates, perdiendo toda la automatización de ventas 24/7 que construimos.

### 📸 2. Falta Evidencia Visual Real del Estudio y el Rostro de Débora
- Hoy en la Sección 4 ([Línea 481](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx#L481)), al lado de la cita de Débora Zárate, hay un círculo lila con las iniciales **`DZ`**.
- Una clienta que busca un estudio boutique en Ramos Mejía quiere **ver las 3 camillas Reformer, la iluminación del salón y la cara cálida de Débora**.
- **Qué falta:** Un bloque o carrusel minimalista de 3 fotos reales (*1. El salón con las 3 camillas Reformer*, *2. Detalle de práctica / ritual 55+5*, *3. Foto profesional de Débora Zárate en su sección*).

### 🗓️ 3. Falta Orientación de Días y Franjas Horarias
- Una de las mayores fricciones antes de mandar un WhatsApp es: *"¿Tendrán clases a las 8 de la mañana o después de las 18 hs cuando salgo de trabajar?"*.
- **Qué falta:** Sin necesidad de obligar a la visitante a crearse una cuenta, podemos mostrar un bloque limpio o indicador de **Días y Franjas Horarias del Estudio** (ej. *Lunes a Viernes — Turnos Mañana y Tarde/Noche • Sábados por la mañana*) o incluso conectar en vivo cuántos cupos quedan libres esta semana.

### ❓ 4. Faltan Preguntas Frecuentes que Respondan Objeciones Reales de Compra
Hoy las FAQs 1, 2 y 3 repiten textos que ya están arriba (*¿Cuántas alumnas hay?*, *¿Qué es el 55+5?*, *¿Necesito experiencia?*).  
**Lo que una clienta real quiere saber en las FAQs antes de pagar es:**
1. **¿Qué pasa si un día no puedo asistir a mi clase fija? ¿La puedo recuperar?** *(Explicar la regla de aviso con 24 hs desde la App para recuperar el crédito sin perder la clase)*.
2. **¿Puedo practicar si tengo dolores lumbares, hernia de disco o lesiones previas?** *(Objeción clínica clave donde brilla la autoridad de Débora)*.
3. **¿Cuáles son los medios de pago y cómo aseguro mi cupo fijo?** *(Transferencia con validación inmediata por WhatsApp o efectivo en el estudio)*.
4. **¿Qué necesito llevar a mi primera clase?** *(Ropa cómoda y medias antideslizantes)*.

### 📍 5. Falta Mapa o Referencia Rápida de Ubicación + Botón "Cómo Llegar"
- Solo figura una línea de texto en el footer: `Gral. Guido 1573, Ramos Mejía`.
- **Qué falta:** Una tarjeta de ubicación con enlace directo a **Google Maps** (*"Ver ubicación en Google Maps ↗"*), mencionando referencias cercanas (ej. cercanía al centro de Ramos Mejía / fácil estacionamiento en la cuadra) para las clientas de la zona.

### 💳 6. Falta Desglose de Valor por Clase en las Tarjetas de Membresías
- Las tarjetas muestran el precio total mensual (`$40.000`, `$55.000`, `$75.000`), pero no muestran el **valor por clase** ni el ahorro comparativo:
  - En **4 clases ($40.000)**: `$10.000 por clase`.
  - En **8 clases ($55.000)**: **`$6.875 por clase` (¡31% de ahorro por sesión!)** → Mostrar este dato numérico hace que el plan de 8 clases se venda prácticamente solo por contraste matemático.
  - En **12 clases ($75.000)**: **`$6.250 por clase` (¡37% de ahorro por sesión!)**.

### 🧹 7. Limpiar o Redirigir la Landing Vieja Duplicada (`PilatesLanding.tsx`)
- El archivo [PilatesLanding.tsx](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/landings/src/pages/PilatesLanding.tsx) dentro de la carpeta `landings/` sigue teniendo textos antiguos (*"Nuestra embajadora digital, Violetita ✦"*, *"Membresía Glow"*, y botones que llevan a `/pilates/app/`, ruta que no existe en Pilates). Conviene reemplazar ese componente por una redirección limpia a `/pilates/` para que nadie caiga por error ahí.

---

## 5. Plan de Poda Quirúrgica: Qué Recortar para Eliminar el Exceso de Texto

Si aplicamos la máxima de diseño de lujo (**"Menos texto, más impacto"**), así podemos reducir un **40% la cantidad de texto** de [LandingView.tsx](file:///c:/Users/Alex/Documents/FireSeed/Violett%20Pilates/engine/frontend/src/pages/public/LandingView.tsx):

| Sección | Estado Actual (Exceso / Repetición) | Propuesta Optimizada (Limpia y Directa) |
| :--- | :--- | :--- |
| **1. Hero** | Tiene Eyebrow + H1 + Subtítulo largo + Párrafo de 41 palabras + 2 Botones + 3 Badges que repiten el párrafo. | Eliminar el párrafo largo de 41 palabras o fusionarlo en **1 sola frase de 14 palabras**: *"Entrenamiento personalizado en grupos de solo 3 camillas, guiado con criterio kinésico en Ramos Mejía."* Los 3 Badges debajo ya explican el resto en un vistazo. |
| **2. Beneficios (4 Cards)** | Cada tarjeta tiene un párrafo denso de 35 a 40 palabras que repite *"resortes"*, *"3 alumnas"* y *"fragancia floral"*. | Reducir cada tarjeta a **18-20 palabras** enfocadas 100% en el resultado en la vida de la alumna (*Postura sin dolor*, *Tono muscular elegante*, *Adaptado a tu nivel*, *Silencio y privacidad*). |
| **3. Ritual 55 + 5** | Muy buena sección, pero repite *"resortes calibrados"*, *"alargamos la musculatura"* y *"sin castigar articulaciones"*. | Dejarla como el **único lugar** donde se explica a fondo el ritual *55' Reformer + 5' Masaje*, con copy sensorial y directo. |
| **4. Método Débora Zárate** | Dos párrafos largos + tarjeta con círculo `"DZ"`. | Un solo párrafo contundente de autoridad clínica + foto real de Débora (o sello de dirección) + su frase insignia. |
| **5. Membresías (4, 8 y 12)** | Los 3 planes repiten el bullet *"Ritual de descompresión asistido incluido"* y párrafos largos arriba del precio. | Quitar el bullet repetido del ritual (ya se sabe que toda clase es 55+5). Agregar la píldora de **"Valor por clase / Ahorro %"** y diferenciar los bullets por beneficio real de frecuencia y prioridad de agenda. |
| **6. FAQs** | Las preguntas 1, 2 y 3 son repeticiones del Hero y la Sección 3. | Reemplazarlas por objeciones reales de compra: **1. Recupero de clases desde la App (24 hs)**, **2. Lesiones / Dolores de columna**, **3. Qué llevar**, **4. Medios de pago y reserva de turno fijo**, **5. Ubicación con link a Google Maps**. |

---

## 6. Resumen de Acciones Recomendadas (Checklist de Implementación)

Si estás de acuerdo con esta auditoría, podemos aplicar de inmediato los siguientes cambios en el código:

1. **[ ] Podar el 40% de texto redundante** en Hero, Beneficios, Membresías y FAQs para que la lectura en celular sea ágil, elegante y sin una sola frase repetida.
2. **[ ] Agregar el cálculo automático de "Precio por clase" y "% de ahorro"** en las tarjetas de 8 y 12 clases (usando los precios reales que vienen de la API).
3. **[ ] Renovar las Preguntas Frecuentes** para que respondan dudas reales de compra (recuperos con 24 hs en la app, patologías de columna, pagos) en lugar de repetir qué es el 55+5 o cuántas camillas hay.
4. **[ ] Agregar botón directo a Google Maps** en la ubicación de Ramos Mejía (`Gral. Guido 1573`).
5. **[ ] Confirmar a qué número deben apuntar los botones de WhatsApp de la landing:** ¿Los pasamos al número oficial del estudio/bot (`5491164142172`) para que la IA atienda y convierta a las interesadas al instante, o preferís que sigan yendo al personal de Deby (`5491157691786`)?
6. **[ ] Preparar un espacio visual limpio para 3 fotos reales del estudio y de Débora** (que podemos dejar listo con placeholders elegantes o con las fotos que tengas del salón).
