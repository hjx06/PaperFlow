export const strong = (value: string) =>
  value.length >= 8 && value.length <= 128 && /\p{L}/u.test(value) && /\p{Nd}/u.test(value);
