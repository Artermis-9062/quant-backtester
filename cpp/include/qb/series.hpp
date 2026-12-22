#pragma once

#include <cstddef>
#include <vector>

namespace qb {

// A list of numbers over time, for example one equity value per day. It owns its numbers.
//
// This class is the C++ readiness drill (task E1). The point is not the maths, it is the five
// special member functions: what happens when a Series is created, copied, moved and destroyed.
//
//   copy: b gets its OWN buffer (changing b never changes a).
//   move: b STEALS a's buffer (no numbers are copied; a is left valid but empty-ish).
class Series {
 public:
  // Given: nothing.            Expected: size() == 0, empty() == true.
  Series() = default;

  // Purpose: build a Series from numbers you already have, taking ownership of them.
  // Given: std::vector<double>{100.0, 110.0, 99.0}.   Expected: size() == 3, at(1) == 110.0.
  explicit Series(std::vector<double> values);

  // Copy constructor. Purpose: make an independent duplicate.
  // Given: a = {1, 2, 3}; Series b(a); b.push_back(4).
  // Expected: a.size() == 3, b.size() == 4, a.data() != b.data().
  Series(const Series& other);

  // Move constructor. Purpose: hand over the buffer without copying the numbers.
  // Given: a = {1, 2, 3}; const double* p = a.data(); Series b(std::move(a)).
  // Expected: b.data() == p (same memory, nothing copied), b.size() == 3. Must be noexcept.
  Series(Series&& other) noexcept;

  // Copy assignment. Same result as the copy constructor, onto an existing object.
  // Must be safe when you assign an object to itself (a = a leaves a unchanged).
  Series& operator=(const Series& other);

  // Move assignment. Same result as the move constructor, onto an existing object. noexcept.
  Series& operator=(Series&& other) noexcept;

  ~Series() = default;

  // Purpose: append the next value (the next day's equity).
  // Given: a = {1, 2}; a.push_back(3).   Expected: size() == 3, last() == 3.
  void push_back(double value);

  // Given: a = {100, 110}.   Expected: size() == 2.
  std::size_t size() const;

  // Given: a default-constructed Series.   Expected: true.
  bool empty() const;

  // Purpose: read value number i (0 is the first).
  // Given: a = {100, 110, 99}.   Expected: at(0) == 100, at(2) == 99.
  // Throws std::out_of_range if i >= size().
  double at(std::size_t i) const;

  // Given: a = {100, 110, 99}.   Expected: last() == 99.
  // Throws std::out_of_range if the Series is empty.
  double last() const;

  // Pointer to the first number (used by the tests to see whether memory was copied or moved).
  const double* data() const;

  // Purpose: how much the quantity grew from the first value to the last, as a fraction.
  //   total_return = last / first - 1
  // Given: a = {100, 110, 99}.   Expected: 99 / 100 - 1 = -0.01.  A single value gives 0.0.
  // Throws std::out_of_range if the Series is empty.
  double total_return() const;

 private:
  std::vector<double> values_;
};

}  // namespace qb
