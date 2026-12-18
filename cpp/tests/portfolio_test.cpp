#include <gtest/gtest.h>

#include <array>
#include <stdexcept>
#include <utility>

#include "qb/portfolio.hpp"

using qb::Portfolio;

TEST(Portfolio, StartsAsAllCash) {
  Portfolio p(1000.0, 2);
  const std::array<double, 2> prices{100.0, 50.0};
  EXPECT_DOUBLE_EQ(p.cash(), 1000.0);
  EXPECT_DOUBLE_EQ(p.equity(prices), 1000.0);
}

TEST(Portfolio, BuyMovesCashIntoSharesAndPaysCommission) {
  Portfolio p(1000.0, 2);
  p.apply_fill(0, 5.0, 100.0, 2.0);  // buy 5 @ 100, commission 2
  EXPECT_DOUBLE_EQ(p.cash(), 1000.0 - 500.0 - 2.0);
  EXPECT_DOUBLE_EQ(p.shares()[0], 5.0);
  const std::array<double, 2> prices{120.0, 50.0};
  EXPECT_DOUBLE_EQ(p.equity(prices), 498.0 + 5.0 * 120.0);  // cash + marked shares
}

TEST(Portfolio, SellRaisesCashAndShortsAreAllowed) {
  Portfolio p(1000.0, 1);
  p.apply_fill(0, -4.0, 100.0, 0.0);  // short 4 @ 100
  EXPECT_DOUBLE_EQ(p.cash(), 1400.0);
  EXPECT_DOUBLE_EQ(p.shares()[0], -4.0);
  const std::array<double, 1> up{110.0};
  EXPECT_DOUBLE_EQ(p.equity(up), 1400.0 - 440.0);  // price rose, the short lost 40
}

TEST(Portfolio, CopyIsIndependentOfTheOriginal) {
  Portfolio a(1000.0, 1);
  a.apply_fill(0, 1.0, 100.0, 0.0);
  Portfolio b = a;
  b.apply_fill(0, 1.0, 100.0, 0.0);
  EXPECT_DOUBLE_EQ(a.shares()[0], 1.0);
  EXPECT_DOUBLE_EQ(b.shares()[0], 2.0);
}

TEST(Portfolio, MoveTransfersStateWithoutCopyingTheBuffer) {
  Portfolio a(1000.0, 3);
  a.apply_fill(2, 7.0, 10.0, 0.0);
  const double* buffer = a.shares().data();
  Portfolio b = std::move(a);
  EXPECT_EQ(b.shares().data(), buffer);  // same heap block: moved, not copied
  EXPECT_DOUBLE_EQ(b.shares()[2], 7.0);
  EXPECT_DOUBLE_EQ(b.cash(), 930.0);
}

TEST(Portfolio, RejectsBadSymbolIndexAndWrongPriceCount) {
  Portfolio p(1000.0, 2);
  EXPECT_THROW(p.apply_fill(2, 1.0, 100.0, 0.0), std::out_of_range);
  const std::array<double, 3> wrong{1.0, 2.0, 3.0};
  EXPECT_THROW(static_cast<void>(p.equity(wrong)), std::invalid_argument);
}
