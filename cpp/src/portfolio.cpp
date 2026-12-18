#include "qb/portfolio.hpp"

#include <stdexcept>

namespace qb {

Portfolio::Portfolio(double initial_cash, std::size_t n_symbols)
    : cash_(initial_cash), shares_(n_symbols, 0.0) {}

double Portfolio::equity(std::span<const double> prices) const {
  if (prices.size() != shares_.size()) {
    throw std::invalid_argument("Portfolio::equity: price count does not match symbol count");
  }
  double total = cash_;
  for (std::size_t i = 0; i < shares_.size(); ++i) total += shares_[i] * prices[i];
  return total;
}

void Portfolio::apply_fill(std::size_t symbol, double quantity, double price, double commission) {
  if (symbol >= shares_.size()) throw std::out_of_range("Portfolio::apply_fill: bad symbol index");
  shares_[symbol] += quantity;
  cash_ -= quantity * price + commission;
}

}  // namespace qb
