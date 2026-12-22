#include "qb/series.hpp"

#include <stdexcept>
#include <utility>

namespace qb {

// Task E1: write each body. The contract for every function is in include/qb/series.hpp
// (purpose, Given, Expected). The tests are in tests/series_test.cpp: do not edit them.
// Write the five special member functions explicitly, even though "= default" would pass:
// the drill is to see what each one does.

Series::Series(std::vector<double> /*values*/) {
  // TODO
}

Series::Series(const Series& /*other*/) {
  // TODO
}

Series::Series(Series&& /*other*/) noexcept {
  // TODO
}

Series& Series::operator=(const Series& /*other*/) {
  // TODO
  return *this;
}

Series& Series::operator=(Series&& /*other*/) noexcept {
  // TODO
  return *this;
}

void Series::push_back(double /*value*/) {
  // TODO
}

std::size_t Series::size() const {
  // TODO
  return 0;
}

bool Series::empty() const {
  // TODO
  return true;
}

double Series::at(std::size_t /*i*/) const {
  // TODO
  return 0.0;
}

double Series::last() const {
  // TODO
  return 0.0;
}

const double* Series::data() const {
  // TODO
  return nullptr;
}

double Series::total_return() const {
  // TODO
  return 0.0;
}

}  // namespace qb
