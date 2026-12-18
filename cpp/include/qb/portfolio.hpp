#pragma once
#include <cstddef>
#include <span>
#include <vector>

namespace qb {

// Cash plus one share count per symbol. Mirrors quantlib.engine.Portfolio:
//   equity = cash + sum_i shares_i * price_i
//   a fill of quantity q at price p with commission c:  cash -= q*p + c;  shares_i += q
// Symbols are identified by index (0..n-1), fixed at construction: no string lookups in the hot path.
class Portfolio {
 public:
  Portfolio(double initial_cash, std::size_t n_symbols);

  [[nodiscard]] double cash() const noexcept { return cash_; }
  [[nodiscard]] std::span<const double> shares() const noexcept { return shares_; }

  // Mark-to-market value. Throws std::invalid_argument if prices.size() != n_symbols.
  [[nodiscard]] double equity(std::span<const double> prices) const;

  // Throws std::out_of_range if symbol >= n_symbols. quantity > 0 buys, < 0 sells; commission >= 0.
  void apply_fill(std::size_t symbol, double quantity, double price, double commission);

 private:
  double cash_;
  std::vector<double> shares_;
};

}  // namespace qb
