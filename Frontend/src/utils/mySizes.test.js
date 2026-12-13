import { fitsMySizes, hasSavedSizes } from './mySizes'
import { CATEGORIES, getSizesForCategory, getSizeGroup } from '@/config/constants'

describe('size lists', () => {
  test('each category gets its own list', () => {
    expect(getSizesForCategory('Tops')).toEqual(['XS', 'S', 'M', 'L', 'XL', 'XXL'])
    expect(getSizesForCategory('Dresses')).toEqual(getSizesForCategory('Tops'))
    expect(getSizesForCategory('Shoes')).toHaveLength(13)
    expect(getSizesForCategory('Shoes')[0]).toBe('EU 35')
    expect(getSizesForCategory('Shoes')[12]).toBe('EU 47')
    expect(getSizesForCategory('Accessories')).toEqual(['One size'])
  })

  test('unknown or missing category has no sizes', () => {
    expect(getSizesForCategory('')).toEqual([])
    expect(getSizesForCategory('Hats')).toEqual([])
  })

  test('category match ignores case', () => {
    expect(getSizeGroup('tops')).toBe('tops')
    expect(getSizeGroup('SHOES')).toBe('shoes')
  })

  test('categories are the listing categories', () => {
    expect(CATEGORIES).toEqual(['Tops', 'Bottoms', 'Dresses', 'Jackets', 'Sweaters', 'Shoes', 'Accessories'])
  })
})

describe('My sizes', () => {
  const sizes = { tops: 'M', bottoms: 'L', shoes: 'EU 42' }

  test('needs at least one saved size', () => {
    expect(hasSavedSizes(null)).toBe(false)
    expect(hasSavedSizes({ tops: null, bottoms: '', shoes: null })).toBe(false)
    expect(hasSavedSizes({ tops: null, bottoms: null, shoes: 'EU 40' })).toBe(true)
  })

  test('matches each category against its own saved size', () => {
    expect(fitsMySizes({ category: 'Tops', size: 'M' }, sizes)).toBe(true)
    expect(fitsMySizes({ category: 'Jackets', size: 'M' }, sizes)).toBe(true)
    expect(fitsMySizes({ category: 'Sweaters', size: 'L' }, sizes)).toBe(false)
    expect(fitsMySizes({ category: 'Bottoms', size: 'L' }, sizes)).toBe(true)
    expect(fitsMySizes({ category: 'Bottoms', size: 'M' }, sizes)).toBe(false)
    expect(fitsMySizes({ category: 'Shoes', size: 'EU 42' }, sizes)).toBe(true)
  })

  test('a category with no saved size, accessories and Other never match', () => {
    expect(fitsMySizes({ category: 'Shoes', size: 'EU 42' }, { tops: 'M' })).toBe(false)
    expect(fitsMySizes({ category: 'Accessories', size: 'One size' }, sizes)).toBe(false)
    expect(fitsMySizes({ category: 'Bottoms', size: 'Other' }, sizes)).toBe(false)
  })
})
