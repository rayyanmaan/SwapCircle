/**
 * Frontend Configuration Constants
 * Centralized defaults for API URLs and placeholders
 */

const DEFAULT_API_BASE_URL =
  typeof window !== 'undefined'
    ? `${window.location.protocol}//${window.location.hostname}:8000`
    : 'http://localhost:8000';

// API Configuration
export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || DEFAULT_API_BASE_URL;

// Placeholder images
export const PLACEHOLDER_IMAGE_URL = process.env.NEXT_PUBLIC_PLACEHOLDER_URL || '/placeholder.svg';

// Validate API URL in development
if (typeof window !== 'undefined' && !API_BASE_URL.startsWith('http')) {
  console.warn('Invalid API_BASE_URL:', API_BASE_URL, 'defaulting to', DEFAULT_API_BASE_URL);
}

// Credit economy — mirrors Backend/config_defaults/credit_config.py
export const CREDIT_PEG_USD = 2.0;
export const CREDITS_PER_UPLOAD = 1;
export const CREDITS_PER_COMPLETED_SWAP = 1;

export const CREDIT_LISTING_MIN = 1;
export const CREDIT_LISTING_MAX = 15;
export const MONEY_LISTING_MIN = 1;
export const MONEY_LISTING_MAX = 75;

export const LISTING_TYPE_CREDITS = 'credits';
export const LISTING_TYPE_MONEY = 'money';
export const LISTING_TYPE_BOTH = 'both';

// Membership tiers
export const TIER_SWAPPER = 'swapper';
export const TIER_CURATOR = 'curator';
export const TIER_CIRCLE = 'circle';

export const MEMBERSHIP_TIERS = {
  [TIER_SWAPPER]: {
    id: TIER_SWAPPER,
    name: 'Swapper',
    price_usd: 0,
    listing_cap: 10,
    monthly_swap_request_cap: 10,
    monthly_bonus_credits: 0,
    can_list_for_money: false,
  },
  [TIER_CURATOR]: {
    id: TIER_CURATOR,
    name: 'Curator',
    price_usd: 5.99,
    listing_cap: 25,
    monthly_swap_request_cap: null,
    monthly_bonus_credits: 3,
    can_list_for_money: false,
  },
  [TIER_CIRCLE]: {
    id: TIER_CIRCLE,
    name: 'Circle',
    price_usd: 11.99,
    listing_cap: null,
    monthly_swap_request_cap: null,
    monthly_bonus_credits: 6,
    can_list_for_money: true,
  },
};

export const getTier = (tierId) =>
  MEMBERSHIP_TIERS[tierId] || MEMBERSHIP_TIERS[TIER_SWAPPER];

// Credit top-up packs — available to all tiers
export const CREDIT_PACKS = [
  { id: 'small', credits: 5, price_usd: 7.99 },
  { id: 'medium', credits: 15, price_usd: 21.99 },
  { id: 'large', credits: 30, price_usd: 39.99 },
];

export default {
  API_BASE_URL,
  PLACEHOLDER_IMAGE_URL,
  CREDIT_PEG_USD,
  CREDITS_PER_UPLOAD,
  CREDITS_PER_COMPLETED_SWAP,
  CREDIT_LISTING_MIN,
  CREDIT_LISTING_MAX,
  MONEY_LISTING_MIN,
  MONEY_LISTING_MAX,
  LISTING_TYPE_CREDITS,
  LISTING_TYPE_MONEY,
  LISTING_TYPE_BOTH,
  TIER_SWAPPER,
  TIER_CURATOR,
  TIER_CIRCLE,
  MEMBERSHIP_TIERS,
  getTier,
  CREDIT_PACKS,
};
