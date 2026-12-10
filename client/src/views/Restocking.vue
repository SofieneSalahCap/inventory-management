<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
      <p class="note">{{ t('restocking.filtersNote') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="card budget-card">
        <label class="budget-label" for="restock-budget">
          {{ t('restocking.budgetLabel') }}:
          <strong>{{ currencySymbol }}{{ budget.toLocaleString() }}</strong>
        </label>
        <input
          id="restock-budget"
          v-model.number="budget"
          class="budget-slider"
          type="range"
          min="0"
          :max="maxBudget"
          step="1000"
          :style="{ '--fill': sliderFill }"
          :disabled="submitting"
        />
        <div class="slider-scale">
          <span>{{ currencySymbol }}0</span>
          <span>{{ currencySymbol }}{{ maxBudget.toLocaleString() }}</span>
        </div>
      </div>

      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.budget') }}</div>
          <div class="stat-value">{{ currencySymbol }}{{ budget.toLocaleString() }}</div>
        </div>
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.allocated') }}</div>
          <div class="stat-value">{{ currencySymbol }}{{ allocated.toLocaleString() }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.remaining') }}</div>
          <div class="stat-value">{{ currencySymbol }}{{ remaining.toLocaleString() }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.itemsRecommended') }}</div>
          <div class="stat-value">{{ lines.length }}</div>
        </div>
      </div>

      <div v-if="submitError" class="error" role="alert">{{ submitError }}</div>
      <div v-if="placedOrder" class="success-banner" role="status">
        <span>
          {{ t('restocking.success', { orderNumber: placedOrder.order_number, days: placedOrder.lead_time_days }) }}
        </span>
        <router-link to="/orders" class="banner-link">{{ t('restocking.viewOrders') }}</router-link>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendations') }}</h3>
          <div class="order-actions">
            <span v-if="lines.length > 0" class="lead-time">
              {{ t('restocking.orderLeadTime') }}:
              <strong>{{ t('restocking.days', { count: orderLeadTime }) }}</strong>
            </span>
            <button
              type="button"
              class="place-order-btn"
              :disabled="lines.length === 0 || submitting"
              @click="placeOrder"
            >
              {{ submitting ? t('restocking.placing') : t('restocking.placeOrder') }}
            </button>
          </div>
        </div>

        <div v-if="lines.length === 0" class="empty-state">
          {{ shortfallItems.length === 0 ? t('restocking.noShortfalls') : t('restocking.empty') }}
        </div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.itemName') }}</th>
                <th>{{ t('restocking.table.supplier') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th>{{ t('restocking.table.shortfall') }}</th>
                <th>{{ t('restocking.table.quantity') }}</th>
                <th>{{ t('restocking.table.unitCost') }}</th>
                <th>{{ t('restocking.table.lineTotal') }}</th>
                <th>{{ t('restocking.table.leadTime') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="line in lines" :key="line.item_sku">
                <td><strong>{{ line.item_sku }}</strong></td>
                <td>{{ translateProductName(line.item_name) }}</td>
                <td>{{ line.supplier_name }}</td>
                <td>
                  <span :class="['badge', line.trend]">{{ t(`trends.${line.trend}`) }}</span>
                </td>
                <td>{{ line.shortfall.toLocaleString() }}</td>
                <td><strong>{{ line.quantity.toLocaleString() }}</strong></td>
                <td>{{ currencySymbol }}{{ line.unit_cost.toLocaleString() }}</td>
                <td><strong>{{ currencySymbol }}{{ line.line_total.toLocaleString() }}</strong></td>
                <td>{{ line.lead_time_days }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <p class="note">{{ t('restocking.resetNote') }}</p>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'

// Higher weight = restocked earlier when the budget cannot cover everything
const TREND_WEIGHTS = { increasing: 1.5, stable: 1.0, decreasing: 0.5 }

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency, translateProductName } = useI18n()

    const currencySymbol = computed(() => {
      return currentCurrency.value === 'JPY' ? '¥' : '$'
    })

    const loading = ref(true)
    const error = ref(null)
    const forecasts = ref([])
    const budget = ref(0)
    const submitting = ref(false)
    const submitError = ref(null)
    const placedOrder = ref(null)

    // Only items whose forecast exceeds stock need restocking
    const shortfallItems = computed(() => {
      return forecasts.value
        .map(f => ({
          ...f,
          shortfall: Math.max(0, f.forecasted_demand - f.current_stock)
        }))
        .filter(f => f.shortfall > 0)
    })

    // Cost of covering every shortfall, rounded up to the slider step so the max
    // position always affords everything. Guard keeps the slider usable when empty.
    const maxBudget = computed(() => {
      const total = shortfallItems.value.reduce((sum, i) => sum + i.shortfall * i.unit_cost, 0)
      return Math.max(1000, Math.ceil(total / 1000) * 1000)
    })

    const sliderFill = computed(() => `${(budget.value / maxBudget.value) * 100}%`)

    const lines = computed(() => {
      const ranked = [...shortfallItems.value].sort((a, b) => {
        const scoreA = (TREND_WEIGHTS[a.trend] ?? 1) * a.shortfall
        const scoreB = (TREND_WEIGHTS[b.trend] ?? 1) * b.shortfall
        return scoreB - scoreA
      })

      let left = budget.value
      const result = []
      for (const item of ranked) {
        // A zero or invalid unit cost would give Infinity/NaN quantities, so skip it
        if (!(item.unit_cost > 0)) continue
        // Never exceed the shortfall: the server rejects larger quantities
        const quantity = Math.min(item.shortfall, Math.floor(left / item.unit_cost))
        // No break on failure: a cheaper item further down the ranking may still fit
        if (quantity > 0) {
          const lineTotal = quantity * item.unit_cost
          result.push({ ...item, quantity, line_total: lineTotal })
          left -= lineTotal
        }
      }
      return result
    })

    const allocated = computed(() => lines.value.reduce((sum, l) => sum + l.line_total, 0))
    const remaining = computed(() => budget.value - allocated.value)

    // The order arrives when its slowest supplier delivers
    const orderLeadTime = computed(() => {
      return lines.value.reduce((max, l) => Math.max(max, l.lead_time_days), 0)
    })

    const loadForecasts = async () => {
      try {
        loading.value = true
        error.value = null
        forecasts.value = await api.getDemandForecasts()
        // Start at the full-coverage budget so the recommendation is immediately useful
        budget.value = maxBudget.value
      } catch (err) {
        error.value = t('restocking.loadError') + ': ' + err.message
      } finally {
        loading.value = false
      }
    }

    const placeOrder = async () => {
      // Guard here as well as via :disabled to prevent double submits
      if (submitting.value || lines.value.length === 0) return
      submitting.value = true
      submitError.value = null
      placedOrder.value = null
      try {
        placedOrder.value = await api.createRestockOrder({
          items: lines.value.map(l => ({ item_sku: l.item_sku, quantity: l.quantity }))
        })
      } catch (err) {
        submitError.value = err.response?.data?.detail || t('restocking.submitError')
        // detail can be a validation array for 422 responses
        if (typeof submitError.value !== 'string') {
          submitError.value = JSON.stringify(submitError.value)
        }
      } finally {
        submitting.value = false
      }
    }

    onMounted(loadForecasts)

    return {
      t,
      translateProductName,
      currencySymbol,
      loading,
      error,
      budget,
      maxBudget,
      sliderFill,
      shortfallItems,
      lines,
      allocated,
      remaining,
      orderLeadTime,
      submitting,
      submitError,
      placedOrder,
      placeOrder
    }
  }
}
</script>

<style scoped>
.note {
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  margin-top: var(--space-2);
}

.budget-label {
  display: block;
  font-size: var(--text-base);
  color: var(--color-text-muted);
  margin-bottom: var(--space-4);
}

.budget-label strong {
  color: var(--color-text);
  font-size: var(--text-lg);
}

.slider-scale {
  display: flex;
  justify-content: space-between;
  margin-top: var(--space-2);
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

/* Slider: --fill paints the filled portion of the track (WebKit has no ::-webkit-slider-progress cross-browser) */
.budget-slider {
  -webkit-appearance: none;
  appearance: none;
  width: 100%;
  height: 8px;
  border-radius: var(--radius-xs);
  outline: none;
  cursor: pointer;
  background: linear-gradient(to right, var(--color-accent-light) 0, var(--color-accent-light) var(--fill, 0%), var(--color-border) var(--fill, 0%), var(--color-border) 100%);
}

.budget-slider:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.budget-slider::-webkit-slider-runnable-track {
  height: 8px;
  border-radius: var(--radius-xs);
  background: transparent;
}

.budget-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 20px;
  height: 20px;
  margin-top: calc(-1 * var(--space-2));
  border-radius: 50%;
  background: var(--color-surface);
  border: 2px solid var(--color-accent);
  box-shadow: var(--shadow-sm);
  transition: transform 0.15s ease;
}

.budget-slider:hover::-webkit-slider-thumb {
  transform: scale(1.1);
}

.budget-slider:focus-visible::-webkit-slider-thumb {
  box-shadow: var(--focus-ring);
}

.budget-slider::-moz-range-track {
  height: 8px;
  border-radius: var(--radius-xs);
  background: var(--color-border);
}

.budget-slider::-moz-range-progress {
  height: 8px;
  border-radius: var(--radius-xs);
  background: var(--color-accent-light);
}

.budget-slider::-moz-range-thumb {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--color-surface);
  border: 2px solid var(--color-accent);
  box-shadow: var(--shadow-sm);
}

.budget-slider:focus-visible::-moz-range-thumb {
  box-shadow: var(--focus-ring);
}

.order-actions {
  display: flex;
  align-items: center;
  gap: var(--space-4);
}

.lead-time {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.lead-time strong {
  color: var(--color-text);
}

.place-order-btn {
  background: var(--color-accent);
  color: var(--color-surface);
  border: 1px solid var(--color-accent);
  border-radius: var(--radius-md);
  padding: var(--space-2) var(--space-5);
  font-size: var(--text-sm);
  font-weight: var(--weight-semibold);
  cursor: pointer;
  transition: background 0.2s ease;
}

.place-order-btn:hover:not(:disabled) {
  background: var(--color-accent-strong);
}

.place-order-btn:focus-visible {
  outline: 2px solid var(--color-accent-border);
  outline-offset: 2px;
}

.place-order-btn:disabled {
  background: var(--color-border-strong);
  border-color: var(--color-border-strong);
  cursor: not-allowed;
}

.success-banner {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-4);
  background: var(--color-success-faint);
  border: 1px solid var(--color-success-border);
  color: var(--color-success-text);
  padding: var(--space-4);
  border-radius: var(--radius-md);
  margin: 0 0 var(--space-5);
  font-size: var(--text-base);
}

.banner-link {
  color: var(--color-success-text-strong);
  font-weight: var(--weight-semibold);
  text-decoration: underline;
  white-space: nowrap;
}

.empty-state {
  text-align: center;
  padding: var(--space-6);
  color: var(--color-text-muted);
  font-size: var(--text-base);
}
</style>
