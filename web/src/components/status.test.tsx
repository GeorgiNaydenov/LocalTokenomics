import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { CostStateBadge } from './status'
import { worstState } from './rank'

describe('cost state label', () => {
  it('names tier unpriced', () => {
    render(<CostStateBadge state="tier_unpriced" />)
    expect(screen.getByText('Tier unpriced')).toBeInTheDocument()
  })

  it('keeps the unpriced label for a model with no rate', () => {
    render(<CostStateBadge state="unpriced" />)
    expect(screen.getByText('Unpriced')).toBeInTheDocument()
  })

  it('ranks tier unpriced above unpriced and below unavailable', () => {
    expect(worstState(['priced', 'unpriced', 'tier_unpriced'])).toBe('tier_unpriced')
    expect(worstState(['tier_unpriced', 'unavailable'])).toBe('unavailable')
  })
})
