**Español** · [English](README.md)

![Reparto de un evento](assets/banner.png)

# Reparto de un evento (event-payout-split)

Calcula cuánto le toca a cada quien cuando cierras un evento o taller con otras personas, y dibuja una tabla para mandársela.

## Qué es esto

Le das las entradas que vendiste, las comisiones de la plataforma y de la tarjeta, los gastos compartidos y el porcentaje de cada organizadora. Te dice cuánto recibe cada una y quién le transfiere a quién, y revisa que cada centavo cuadre. Funciona con cualquier moneda: dólares con centavos, pesos sin decimales, la que uses.

## El problema que resuelve

Después de un taller con dos o tres organizadoras, alguien abre una hoja de cálculo para ver quién pagó el espacio, quién recibió el efectivo en la puerta, cuánto se quedó la plataforma de entradas y cuánto le toca a cada una. Un redondeo mal hecho deja un centavo perdido, o a alguien le devuelven dos veces lo de la merienda. Esto hace la cuenta igual cada vez y se detiene con un error si los números no cuadran.

## Qué hay adentro

- `payout.py`: la calculadora. Un solo archivo; para las cuentas no hay que instalar nada.
- `examples/workshop.json`: un taller inventado en dólares (Ana, Bea y Cleo son inventadas). `examples/workshop-cop.json` es lo mismo en pesos colombianos, sin decimales.
- `tests/`: pruebas de redondeo, comisiones y casos raros, como un evento sin ingresos.
- `.claude/commands/payout.md`: opcional. En Claude Code escribes `/payout`, te hace las preguntas y corre todo.

## Cómo instalarlo

1. Descarga este repo (botón verde **Code** y luego **Download ZIP**) y descomprímelo. Necesitas Python 3: las Mac y casi todas las computadoras con Linux ya lo traen; en Windows lo bajas en [python.org](https://www.python.org/downloads/).
2. Opcional, solo para la tabla en PNG: abre una terminal (la app donde se escriben comandos) en la carpeta y corre `python3 -m pip install pillow`.
3. Copia `examples/workshop.json`, cámbialo con los datos de tu evento y corre:

```bash
python3 payout.py mi-evento.json --png out/mi-evento.png
```

**Sabrás que funcionó cuando** la terminal muestre la tabla y una línea que empieza con `Check:` y termina en `OK`, y el PNG esté en la carpeta `out`.

## Así se ve

![Tabla del reparto del taller de acuarela inventado](assets/example.png)

En el ejemplo inventado, 22 entradas suman $700. Las comisiones se llevan $54,98 y los gastos compartidos $299,55. La ganancia se reparte 50/30/20, y a cada organizadora se le devuelve lo que puso de su bolsillo. Ana recibió casi todo el dinero, así que ella les transfiere su parte a Bea y a Cleo. La tabla sale en inglés; los nombres de las entradas y los gastos salen como tú los escribas.

```mermaid
flowchart LR
  A[Entradas] --> B[menos comisiones]
  B --> C[menos gastos compartidos]
  C --> D[ganancia repartida por %]
  D --> E[más lo que puso cada una]
  E --> F[quién le transfiere a quién]
```

Es seguro porque corre en tu computadora, no se conecta a internet y nada de lo que escribes sale de tu máquina. Es una calculadora, no asesoría contable ni de impuestos.

<details>
<summary>Detalles técnicos</summary>

- **Stack:** Python 3.9+, solo la librería estándar. Pillow para el PNG (opcional).
- **Cómo funciona:** cada monto se vuelve un entero en la unidad más chica de la moneda (centavos, o pesos enteros cuando `decimals` es 0), leído con `decimal`, nunca con floats. Las comisiones en porcentaje se redondean al más cercano (la mitad, hacia arriba). La ganancia se reparte con el método del mayor residuo, así que las partes siempre suman el total: el centavo que sobra va al residuo más grande y, si hay empate, a la primera organizadora de la lista. Una pérdida se reparte igual.
- **Entrada:** el formato está en el docstring al inicio de `payout.py`. Una comisión puede ser un porcentaje, un monto por entrada, un monto fijo o una mezcla. Por defecto se aplica a las entradas que cobró la persona de cuya cuenta salió; con `applies_to` eliges líneas de entradas por nombre.
- **El cuadre:** lo que recibe cada una tiene que sumar las entradas menos las comisiones, y el dinero que ya tiene cada una tiene que sumar lo mismo. Si algo falla, sale con un error en vez de imprimir una tabla mal.
- **Limitaciones:** una moneda por evento. Los porcentajes son fijos sobre la ganancia, así que no hace acuerdos por tramos («Ana se lleva los primeros $200 y después 50/50»).
- **Pruebas:** `python3 -m unittest discover -s tests`. La prueba del PNG se salta si Pillow no está instalado.

</details>

## Preguntas y siguientes pasos

- Lo comparto tal cual: abre un issue y lo miro cuando pueda.
- Licencia MIT.

## Más herramientas así

Publico herramientas gratis como esta en mi newsletter, [Val en Nerd Heart](https://valatnerdheart.substack.com).

## Quién lo hizo

Lo hice yo, [Valeria Alfuzzi](https://www.valeriaalfuzzi.com), consultora de Notion y arquitecta de sistemas con IA en [Nerd Heart](https://nerdheart.net). Si quieres algo así para tu negocio, o tienes una idea para mejorarlo, escríbeme a [team@nerdheart.net](mailto:team@nerdheart.net) o pasa por [valeriaalfuzzi.com](https://www.valeriaalfuzzi.com).
