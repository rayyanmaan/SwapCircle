const nextJest = require('next/jest')
const path = require('path')

const createJestConfig = nextJest({
  dir: './',
})

/** @type {import('jest').Config} */
const customJestConfig = {
  setupFilesAfterEnv: [path.resolve(__dirname, 'jest.setup.js')],
  moduleNameMapper: {
    '^@/(.*)$': '<rootDir>/src/$1',
    '\\.(css|less|scss|sass)$': 'identity-obj-proxy'
  },
  testEnvironment: 'jest-environment-jsdom',
  // Above Testing Library's 5s async timeout (jest.setup.js), so a slow
  // findBy reports its own error instead of a bare test timeout.
  testTimeout: 15000,
}

module.exports = createJestConfig(customJestConfig)
