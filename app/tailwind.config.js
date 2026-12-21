/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: '#0D2B3E',
        tealbrand: '#0E7490',
        gold: '#C49A4E',
      },
    },
  },
  plugins: [],
};
