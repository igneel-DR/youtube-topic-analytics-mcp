/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        surface: {
          950: '#090b10',
          900: '#0f131b',
          800: '#161b26',
          700: '#1f2636',
        },
      },
    },
  },
  plugins: [],
};
