/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: { 50: '#e8eaf6', 500: '#3f51b5', 700: '#303f9f' },
      },
    },
  },
  plugins: [],
};
