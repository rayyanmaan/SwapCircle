/**
 * SwapCircle Theme Configuration — "Studio Circular"
 *
 * Black on warm near-white. Sharp corners. Geist + Geist Mono.
 * Source of truth for tokens lives in src/app/globals.css (@theme); keep in sync.
 */

export const theme = {
  colors: {
    // Primary brand color — ink (monochrome, no hue)
    primary: '#141414',
    primaryHover: '#000000',
    primaryLight: '#5C5C58',
    primaryGradient: 'linear-gradient(135deg, #141414 0%, #000000 100%)',

    // Secondary/accent colors — all resolve to ink/grey now
    secondary: {
      blue: '#141414',
      lightBlue: '#5C5C58',
      lighterBlue: '#9A9A94',
      darkBlue: '#000000',
      veryLightBlue: '#F0EFEA', // grey wash for chips/selected states
    },

    // Neutral colors — near-white to ink scale
    neutral: {
      50: '#FFFFFF',   // surface (cards, modals)
      100: '#FCFCF9',  // paper (page background)
      200: '#EFEEE9',
      300: '#E4E3DD',  // hairline
      400: '#CFCEC7',
      500: '#9A9A94',  // faint ink
      600: '#6E6C64',
      700: '#5C5C58',  // soft ink
      800: '#33322D',
      900: '#141414',  // ink
    },

    // Semantic colors — muted, usability only
    success: '#3B7A57',
    successText: '#2C5C42',
    error: '#B4463A',
    errorText: '#8A342B',
    warning: '#8A6D3B',
    warningText: '#6B5430',
    pending: '#F3EEE4',
    pendingText: '#6B5430',
    info: '#141414',
    infoText: '#000000',

    // Special colors
    credit: '#F0EFEA',
    creditText: '#141414',

    // Highlight → ink (no colour)
    pop: '#141414',

    // Backgrounds
    background: '#FCFCF9',
    backgroundAlt: '#F6F5F0',

    // Text
    text: {
      primary: '#141414',
      secondary: '#5C5C58',
      tertiary: '#9A9A94',
      inverse: '#FAFAF7',
      blue: '#141414',
    },

    // Borders
    border: '#E4E3DD',
    borderHover: '#141414',
  },

  // Spacing scale (used throughout components)
  spacing: {
    xs: '0.25rem',   // 4px
    sm: '0.5rem',    // 8px
    md: '1rem',      // 16px
    lg: '1.5rem',    // 24px
    xl: '2rem',      // 32px
    '2xl': '3rem',   // 48px
    '3xl': '4rem',   // 64px
    '4xl': '6rem',   // 96px
  },

  // Border radius — Studio Mono is sharp; everything square
  borderRadius: {
    none: '0',
    sm: '0',
    md: '0',
    lg: '0',
    xl: '0',
    full: '0',
  },

  // Depth: borders over shadows; shadows reserved for floating layers
  shadow: {
    none: 'none',
    sm: '0 1px 2px 0 rgba(23, 21, 18, 0.04)',
    md: '0 8px 24px -8px rgba(23, 21, 18, 0.16)',
    lg: '0 16px 40px -12px rgba(23, 21, 18, 0.18)',
    xl: '0 24px 56px -16px rgba(23, 21, 18, 0.22)',
  },

  // Typography
  typography: {
    fontFamily: {
      sans: 'var(--font-geist), ui-sans-serif, system-ui, sans-serif',
      display: 'var(--font-geist), ui-sans-serif, system-ui, sans-serif',
      serif: 'var(--font-geist), ui-sans-serif, system-ui, sans-serif', // legacy alias
      script: 'var(--font-geist), ui-sans-serif, system-ui, sans-serif', // legacy alias
      mono: 'var(--font-geist-mono), ui-monospace, monospace',
    },
    fontSize: {
      xs: '0.75rem',
      sm: '0.875rem',
      base: '1rem',
      lg: '1.125rem',
      xl: '1.25rem',
      '2xl': '1.5rem',
      '3xl': '1.875rem',
      '4xl': '2.25rem',
      '5xl': '3rem',
      '6xl': '3.75rem',
    },
    fontWeight: {
      normal: 400,
      medium: 500,
      semibold: 600,
      bold: 700,
    },
    lineHeight: {
      tight: 1.06,
      normal: 1.5,
      relaxed: 1.75,
    },
  },

  // Transitions
  transition: {
    duration: {
      fast: '150ms',
      normal: '180ms',
      slow: '300ms',
    },
    timingFunction: {
      default: 'ease',
      easeIn: 'ease-in',
      easeOut: 'ease-out',
      linear: 'linear',
    },
  },

  // Breakpoints (for responsive design)
  breakpoints: {
    sm: '640px',
    md: '768px',
    lg: '1024px',
    xl: '1280px',
    '2xl': '1536px',
  },
};

/**
 * Get color by path
 * Example: getColor('primary') or getColor('neutral.900')
 */
export const getColor = (path) => {
  const parts = path.split('.');
  let value = theme.colors;

  for (const part of parts) {
    value = value?.[part];
    if (value === undefined) return path;
  }

  return value;
};

/**
 * Get spacing by key
 */
export const getSpacing = (key) => theme.spacing[key] || key;

/**
 * Get font size by key
 */
export const getFontSize = (key) => theme.typography.fontSize[key] || key;

/**
 * Export theme as default
 */
export default theme;
