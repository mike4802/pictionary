import csv

easy_words = [
    "Santa", "Candy Cane", "Christmas Tree", "Snowman", "Elf",
    "Present", "Stocking", "Sleigh", "Star", "Bell",
    "Wreath", "Ornament", "Snowflake", "Cookie", "Milk",
    "Fireplace", "Chimney", "Angel", "Candle", "Gingerbread Man",
    "Holly", "Mistletoe", "Scarf", "Mittens", "Hot Chocolate",
    "Icicle", "North Pole", "Jingle Bells", "Snowball", "Bow",
    "Ribbon", "Teddy Bear", "Toy Train", "Drummer Boy", "Carrot",
    "Coal", "Rudolph", "Frosty", "Igloo", "Penguin"
]

medium_words = [
    "Reindeer", "Wrapping Paper", "Nutcracker", "Gingerbread House", "Ugly Sweater",
    "Eggnog", "Fruitcake", "Poinsettia", "Advent Calendar", "Christmas Lights",
    "Snow Globe", "Tinsel", "Garland", "Carolers", "Nativity Scene",
    "Three Wise Men", "Manger", "Candy Apple", "Chestnuts", "Yule Log",
    "Winter Wonderland", "Ice Skating", "Sledding", "Snow Angel", "Sugar Plum",
    "Peppermint Bark", "Christmas Card", "Gift Tag", "Naughty List", "Nice List",
    "Elves Workshop", "Blizzard", "Jack Frost", "Scrooge", "Grinch",
    "Polar Express", "White Elephant", "Secret Santa", "Midnight Mass", "Boxing Day"
]

hard_words = [
    "Holy Night", "Angels we have heard on High", "Silent Night", "Deck the Halls", "Winter Solstice",
    "Frankincense", "Myrrh", "Partridge in a Pear Tree", "Twelve Days of Christmas", "A Christmas Carol",
    "Ghost of Christmas Past", "Visions of Sugar Plums", "Chestnuts Roasting on an Open Fire", "Walking in a Winter Wonderland", "Silver Bells",
    "Little Drummer Boy", "O Come All Ye Faithful", "Joy to the World", "Hark the Herald Angels Sing", "We Three Kings",
    "Dashing Through the Snow", "Figgy Pudding", "Wassail", "Mince Pie", "Twas the Night Before Christmas",
    "Holiday Spirit", "Season's Greetings", "Peace on Earth", "Goodwill Toward Men", "Christmas Eve",
    "New Year's Resolution", "Mistletoe Kiss", "Unwrapping Presents", "Trimming the Tree", "Hanging Stockings",
    "Roasting Marshmallows", "Building a Snowman", "Holiday Traffic", "Black Friday", "Cyber Monday"
]

assert len(easy_words) == 40
assert len(medium_words) == 40
assert len(hard_words) == 40

rows = []
for w in easy_words:
    rows.append([w, "Easy"])
for w in medium_words:
    rows.append([w, "Medium"])
for w in hard_words:
    rows.append([w, "Hard"])

filename = "christmas_pictionary_words.csv"
with open(filename, "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerows(rows)

print(f"Generated {len(rows)} rows in {filename}")
