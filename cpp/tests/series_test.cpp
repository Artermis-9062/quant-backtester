#include "qb/series.hpp"

#include <gtest/gtest.h>

#include <stdexcept>
#include <type_traits>
#include <utility>
#include <vector>

using qb::Series;

TEST(Series, DefaultIsEmpty) {
  Series s;
  EXPECT_TRUE(s.empty());
  EXPECT_EQ(s.size(), 0u);
}

TEST(Series, ConstructFromVectorKeepsTheValuesInOrder) {
  Series s(std::vector<double>{100.0, 110.0, 99.0});
  ASSERT_EQ(s.size(), 3u);
  EXPECT_FALSE(s.empty());
  EXPECT_DOUBLE_EQ(s.at(0), 100.0);
  EXPECT_DOUBLE_EQ(s.at(1), 110.0);
  EXPECT_DOUBLE_EQ(s.at(2), 99.0);
}

TEST(Series, PushBackAppendsAndLastSeesIt) {
  Series s(std::vector<double>{1.0, 2.0});
  s.push_back(3.0);
  EXPECT_EQ(s.size(), 3u);
  EXPECT_DOUBLE_EQ(s.last(), 3.0);
}

TEST(Series, AtOutOfRangeThrows) {
  Series s(std::vector<double>{1.0, 2.0});
  EXPECT_THROW(s.at(2), std::out_of_range);
  EXPECT_THROW(s.at(100), std::out_of_range);
  EXPECT_THROW(Series().at(0), std::out_of_range);
}

TEST(Series, LastOnEmptyThrows) {
  EXPECT_THROW(Series().last(), std::out_of_range);
}

TEST(Series, TotalReturnIsLastOverFirstMinusOne) {
  Series s(std::vector<double>{100.0, 110.0, 99.0});
  EXPECT_NEAR(s.total_return(), -0.01, 1e-12);
  EXPECT_DOUBLE_EQ(Series(std::vector<double>{50.0}).total_return(), 0.0);
  EXPECT_THROW(Series().total_return(), std::out_of_range);
}

TEST(Series, CopyConstructorMakesAnIndependentBuffer) {
  Series a(std::vector<double>{1.0, 2.0, 3.0});
  Series b(a);
  b.push_back(4.0);
  EXPECT_EQ(a.size(), 3u);
  EXPECT_EQ(b.size(), 4u);
  EXPECT_NE(a.data(), b.data());
  EXPECT_DOUBLE_EQ(b.at(0), 1.0);
}

TEST(Series, CopyAssignmentMakesAnIndependentBuffer) {
  Series a(std::vector<double>{1.0, 2.0, 3.0});
  Series b(std::vector<double>{9.0});
  b = a;
  b.push_back(4.0);
  EXPECT_EQ(a.size(), 3u);
  EXPECT_EQ(b.size(), 4u);
  EXPECT_NE(a.data(), b.data());
}

TEST(Series, MoveConstructorStealsTheBuffer) {
  Series a(std::vector<double>{1.0, 2.0, 3.0});
  const double* p = a.data();
  Series b(std::move(a));
  EXPECT_EQ(b.data(), p);  // same memory: nothing was copied
  EXPECT_EQ(b.size(), 3u);
  EXPECT_DOUBLE_EQ(b.at(2), 3.0);
}

TEST(Series, MoveAssignmentStealsTheBuffer) {
  Series a(std::vector<double>{1.0, 2.0, 3.0});
  const double* p = a.data();
  Series b(std::vector<double>{9.0});
  b = std::move(a);
  EXPECT_EQ(b.data(), p);
  EXPECT_EQ(b.size(), 3u);
}

TEST(Series, AMovedFromSeriesCanBeAssignedAgain) {
  Series a(std::vector<double>{1.0, 2.0, 3.0});
  Series b(std::move(a));
  a = Series(std::vector<double>{7.0});
  EXPECT_EQ(a.size(), 1u);
  EXPECT_DOUBLE_EQ(a.at(0), 7.0);
  EXPECT_EQ(b.size(), 3u);
}

TEST(Series, SelfAssignmentLeavesTheValuesIntact) {
  Series a(std::vector<double>{1.0, 2.0, 3.0});
  Series& same = a;  // goes through a reference so the compiler does not warn about a = a
  a = same;
  ASSERT_EQ(a.size(), 3u);
  EXPECT_DOUBLE_EQ(a.at(1), 2.0);
  a = std::move(same);
  ASSERT_EQ(a.size(), 3u);
  EXPECT_DOUBLE_EQ(a.at(2), 3.0);
}

TEST(Series, MovesCannotThrow) {
  static_assert(std::is_nothrow_move_constructible_v<Series>);
  static_assert(std::is_nothrow_move_assignable_v<Series>);
  static_assert(std::is_copy_constructible_v<Series>);
  static_assert(std::is_copy_assignable_v<Series>);
  SUCCEED();
}
