import { USER_SIZE_KEYS, getSizeGroup } from '@/config/constants';

// True once the user has saved at least one size in Settings.
export const hasSavedSizes = (sizes) =>
  !!sizes && USER_SIZE_KEYS.some((key) => !!sizes[key]);

// An item fits when its category's saved size matches the item's size.
// Tops, Dresses, Jackets and Sweaters use the saved tops size. Accessories
// have no saved size, so they never match.
export const fitsMySizes = (item, sizes) => {
  if (!item || !sizes) return false;
  const group = getSizeGroup(item.category);
  if (!USER_SIZE_KEYS.includes(group)) return false;
  return !!sizes[group] && item.size === sizes[group];
};
