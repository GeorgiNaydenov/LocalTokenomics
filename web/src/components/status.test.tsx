import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { COST_STATE_META, CostStateBadge } from './status'
import { worstState } from './rank'

describe('cost state label', () => {
  it('names tier unpriced', () => {
    render(<CostStateBadge state="tier_unpriced" />)
    expect(screen.getByText('Tier unpriced')).toBeInTheDocument()
  })

  it('explains that the tokens count and the cost is left out', () => {
    expect(COST_STATE_META.tier_unpriced.help).toContain(
      'Tokens are counted, cost is left out of totals',
    )
    expect(COST_STATE_META.tier_unpriced.label).not.toBe(COST_STATE_META.unpriced.label)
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
