"""O que um livro russo de xadrez escreve e o dicionário do LibreOffice não tem: os sobrenomes dos
enxadristas e alguns termos do jogo.

Ficam fora do `ru_RU.dic`, que é guardado como foi publicado. Cada raiz leva a letra das regras de
flexão dele: com ela o dicionário conhece também "Чигорина" e "Капабланке". O que falta aqui entra
no dicionário do livro, como nos outros idiomas."""

from __future__ import annotations

from typing import Iterator

#: `letras das regras do ru_RU.aff → raízes`.
RAIZES = {
    # Os sobrenomes em -ин, -ов, -ев e -ский.
    "G": """Чигорин Алёхин Каспаров Карпов Спасский Смыслов Боголюбов Полугаевский Тайманов Котов
        Болеславский Ботвинников Романовский Рагозин Рюмин Верлинский Хотимирский Боровский Петров
        Шумов Урусов Симагин Холмов Васюков Балашов Белявский Юсупов Соколов Топалов Нежметдинов
        Панов Зубарев Греков Дворецкий Разуваев Суэтин Антошин Кузьмин Цешковский Долматов Дреев
        Бареев Рублевский Яновский Решевский Кизерицкий Янишев Карякин Алапин""",
    # Os que terminam em consoante, em -й ou em -ь, só no singular.
    "J": """Ласкер Стейниц Шлехтер Тарраш Нимцович Ботвинник Таль Петросян Геллер Штейн Керес Флор
        Файн Фишер Ларсен Портиш Андерсен Цукерторт Стаунтон Блэкберн Маршалл Шпильман Дурас Видмар
        Грюнфельд Земиш Ейтс Томас Тейхман Бернштейн Кмох Штальберг Найдорф Глигорич Унцикер
        Олафссон Хюбнер Тимман Любоевич Ананд Шорт Адамс Карлсен Крамник Рубинштейн Авербах
        Левенфиш Лилиенталь Шифферс Яниш Гуфельд Гельфанд Свидлер Морозевич Грищук Иванчук
        Бронштейн Толуш Фурман Чеховер Кан Майзелис Псахис Халифман Ваганян Блюменфельд Винавер
        Тартаковер Берн Бёрд Дюфрень Лёвенталь Паульсен Кохрен Эванс Филидор Мизес Гунсберг
        Мэзон""",
    "H": "Капабланка Пшепюрка",
    # Os que se declinam como adjetivo, e os adjetivos.
    "A": """Корчной Непомнящий ладейный сицилианский двухкруговой эндшпильный чернопольный""",
    "K": "контргамбит контршанс двуслон",
    "I": "контригра",
    "LQRTU": "фианкеттировать",
    # Os que não se flexionam.
    "": """Нью Морфи Рети Эйве Мароци Пильсбери Сабо Греко Лусена Понциани Лопес Сальве Понсе
        Лабурдонне Дуз Зноско Таррашем Толушем Портишем Янишем фианкетто шевенинген каро канн тай брейк хедж т.д т.п т.е т.к""",
}


def entradas() -> Iterator[str]:
    """As linhas, na forma do `.dic`."""
    for regras, raizes in RAIZES.items():
        for raiz in raizes.split():
            yield f"{raiz}/{regras}" if regras else raiz
