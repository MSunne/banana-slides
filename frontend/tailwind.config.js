/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // 理想学暖橙人文教育主品牌色板
        'brand': {
          DEFAULT: 'var(--brand-primary)',
          light: 'var(--brand-primary-light)',
          dark: 'var(--brand-primary-dark)',
          pale: 'var(--brand-pale)',
          border: 'var(--brand-border)',
          ink: 'var(--brand-ink)',
          50: '#FDF3E7',
          100: '#FCE5CC',
          200: '#F8CE9F',
          300: '#F4AE6B',
          400: '#F28133',
          500: '#E46525',
          600: '#D95F22',
          700: '#B84B18',
        },
        // 兼容映射既有编辑器组件中的语义引用，自动统一为理想学暖橙体系
        'banana': {
          DEFAULT: 'var(--brand-primary)',
          light: 'var(--brand-primary-light)',
          dark: 'var(--brand-primary-dark)',
          pale: 'var(--brand-pale)',
          50: '#FDF3E7',
          100: '#FCE5CC',
          200: '#F8CE9F',
          300: '#F4AE6B',
          400: '#F28133',
          500: '#E46525',
          600: '#D95F22',
        },
        // 暖象牙纸白与暖沙表面体系
        'background': {
          primary: 'var(--bg-primary)',
          secondary: 'var(--bg-secondary)',
          tertiary: 'var(--bg-tertiary)',
          elevated: 'var(--bg-elevated)',
          hover: 'var(--bg-hover)',
        },
        // 温润深炭黑与暖灰褐文字体系
        'foreground': {
          DEFAULT: 'var(--text-primary)',
          primary: 'var(--text-primary)',
          secondary: 'var(--text-secondary)',
          tertiary: 'var(--text-tertiary)',
        },
        // 暖米细边框体系
        'border': {
          DEFAULT: 'var(--border-primary)',
          primary: 'var(--border-primary)',
          secondary: 'var(--border-secondary)',
          hover: 'var(--border-hover)',
        },
        // 功能色
        'success': 'var(--success)',
        'warning': 'var(--warning)',
        'error': 'var(--error)',
        'info': 'var(--info)',
      },
      borderRadius: {
        'card': '18px',
        'panel': '22px',
      },
      boxShadow: {
        'brand': '0 10px 26px -6px rgba(228, 101, 37, 0.34)',
        'yellow': '0 10px 26px -6px rgba(228, 101, 37, 0.30)',
        'warm': '0 6px 24px -8px rgba(45, 28, 16, 0.08)',
        'warm-lg': '0 18px 42px -16px rgba(45, 28, 16, 0.14)',
        'sm': '0 1px 2px rgba(30,27,24,0.04)',
        'md': '0 4px 14px rgba(30,27,24,0.06)',
        'lg': '0 10px 26px rgba(30,27,24,0.08)',
        'xl': '0 20px 36px rgba(30,27,24,0.11)',
        '2xl': '0 25px 50px -12px rgba(30, 27, 24, 0.14)',
      },
      animation: {
        'pulse': 'pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'shimmer': 'shimmer 1.5s infinite',
        'gradient': 'gradient 3s ease infinite',
        'gradient-x': 'gradient-x 2s ease infinite',
        'float': 'float 6s ease-in-out infinite',
        'float-slow': 'float 8s ease-in-out infinite',
        'float-delayed': 'float 7s ease-in-out infinite 1s',
        'fade-in-up': 'fadeInUp 0.65s ease-out forwards',
        'fade-in': 'fadeIn 0.8s ease-out forwards',
        'slide-in-up': 'slideInUp 0.3s ease-out both',
      },
      keyframes: {
        slideInUp: {
          '0%': { opacity: '0', transform: 'translateY(14px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        float: {
          '0%, 100%': { transform: 'translateY(0)' },
          '50%': { transform: 'translateY(-14px)' },
        },
        fadeInUp: {
          '0%': { opacity: '0', transform: 'translateY(16px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        pulse: {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.6' },
        },
        shimmer: {
          '0%': { backgroundPosition: '-200% 0' },
          '100%': { backgroundPosition: '200% 0' },
        },
        gradient: {
          '0%, 100%': { backgroundPosition: '0% 50%' },
          '50%': { backgroundPosition: '100% 50%' },
        },
        'gradient-x': {
          '0%, 100%': { backgroundPosition: '0% 0%' },
          '50%': { backgroundPosition: '100% 0%' },
        },
      },
    },
  },
  plugins: [],
}
