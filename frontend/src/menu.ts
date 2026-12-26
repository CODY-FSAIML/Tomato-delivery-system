export const venues = ["Dum House", "Basil & Brick", "Garden Club"];
export const categories = [
  "Biryani",
  "Curries",
  "Pizza",
  "Burgers",
  "South Indian",
  "Pasta",
  "Bowls",
  "Coffee",
];
export const menu = (
  [
    [
      "rice",
      "Hyderabadi biryani",
      349,
      0,
      0,
      "Long-grain rice, fried onions and slow-cooked chicken",
    ],
    [
      "butter",
      "Butter chicken",
      329,
      0,
      1,
      "Creamy tomato gravy with tender chicken",
    ],
    [
      "pizza",
      "Margherita",
      399,
      1,
      2,
      "Tomato, mozzarella and crisp golden crust",
    ],
    [
      "burger",
      "Double cheeseburger",
      299,
      1,
      3,
      "Two grilled patties, cheddar and house sauce",
    ],
    ["idli", "Steamed idli", 129, 0, 4, "Soft rice cakes and coconut chutney"],
    [
      "farfalle",
      "Garden farfalle",
      279,
      1,
      5,
      "Bow ties with cherry tomatoes and greens",
    ],
    [
      "greens",
      "Harvest bowl",
      249,
      2,
      6,
      "Avocado, chickpeas, sweet potato and fresh leaves",
    ],
    ["coffee", "House latte", 149, 2, 7, "Espresso with silky steamed milk"],
    [
      "paneer",
      "Paneer masala",
      269,
      0,
      1,
      "Paneer cubes in a rich spiced sauce",
    ],
    ["samosa", "Punjabi samosas", 99, 0, 8, "Flaky pastry, peas and potato"],
    ["naan", "Chicken & naan", 299, 0, 1, "Tandoor bread and curry"],
    [
      "ramen",
      "Chilli ramen",
      339,
      2,
      6,
      "Egg, greens and noodles in a spicy broth",
    ],
    ["curry", "House curry", 219, 0, 1, "Slow simmered masala with coriander"],
    ["keema", "Masala keema", 319, 0, 1, "Spiced mince and fresh herbs"],
    ["feast", "Curry duo", 449, 0, 1, "Two seasonal curries for sharing"],
  ] as [string, string, number, number, number, string][]
).map(([id, name, price, venue, category, description]) => ({
  id,
  name,
  price,
  venue,
  category,
  description,
}));
categories.push("Snacks");
export const site = import.meta.env.VITE_SITE_LABEL || "Hyderabad";
export const photo = (id: string) => "/images/food/" + id + ".webp";
