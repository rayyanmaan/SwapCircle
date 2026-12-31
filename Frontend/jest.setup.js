import '@testing-library/jest-dom'
import { configure } from '@testing-library/react'

// waitFor/findBy give up after 1s by default, which is too tight on a busy
// machine or a shared CI runner. Allow up to 5s before an async query fails.
configure({ asyncUtilTimeout: 5000 })

// Use jest-fetch-mock's enabled mocks helper to make `fetch` a mock.
const fetchMock = require('jest-fetch-mock')
fetchMock.enableMocks()

// Default Next.js App Router mock. Components that call useRouter(),
// useSearchParams() etc. need a mounted router, which jsdom tests don't have.
// Individual test files can still override this with their own jest.mock().
jest.mock('next/navigation', () => {
  const router = {
    push: jest.fn(),
    replace: jest.fn(),
    prefetch: jest.fn(),
    back: jest.fn(),
    forward: jest.fn(),
    refresh: jest.fn(),
  }
  return {
    useRouter: () => router,
    useSearchParams: () => new URLSearchParams(),
    usePathname: () => '/',
    useParams: () => ({}),
    redirect: jest.fn(),
    notFound: jest.fn(),
  }
})

// Provide a simple helper to clear localStorage and mocks between tests.
beforeEach(() => {
  jest.clearAllMocks()
  try { localStorage.clear() } catch (e) {}
  if (global.fetch && global.fetch.resetMocks) {
    global.fetch.resetMocks()
  }
})
