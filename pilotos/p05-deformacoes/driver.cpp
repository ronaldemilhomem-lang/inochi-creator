// Copyright (c) 2026 InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
// Research process only. External headers retain their original MPL/BSD notices.
#include <igl/adjacency_matrix.h>
#include <igl/harmonic.h>
#include <igl/lbs_matrix.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <iterator>
#include <locale>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using Clock = std::chrono::steady_clock;
using Matrix = Eigen::MatrixXd;
std::istringstream input;
std::string token() {
  std::string s;
  if (!(input >> s)) throw std::runtime_error("truncated input");
  return s;
}
int count(int maximum) {
  const auto s = token();
  if (s.empty() || s.find_first_not_of("0123456789") != std::string::npos)
    throw std::runtime_error("invalid count");
  const auto v = std::stoull(s);
  if (v > static_cast<std::uint64_t>(maximum)) throw std::runtime_error("count limit");
  return static_cast<int>(v);
}
double number() {
  const auto s = token();
  std::size_t used = 0;
  const auto v = std::stod(s, &used);
  if (used != s.size() || !std::isfinite(v) || std::abs(v) > 1e6)
    throw std::runtime_error("invalid number");
  return v;
}
auto nanos(Clock::time_point start) {
  return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
}
void emit(const Matrix& m) {
  for (Eigen::Index i=0;i<m.rows();++i) {
    for (Eigen::Index j=0;j<m.cols();++j) std::cout << m(i,j) << ' ';
    std::cout << '\n';
  }
}
}

int main(int argc, char** argv) {
  try {
    if (argc != 2 || (std::string(argv[1]) != "manual" && std::string(argv[1]) != "idw4" && std::string(argv[1]) != "harmonic" &&
        std::string(argv[1]) != "idw4-component" && std::string(argv[1]) != "harmonic4-component"))
      throw std::runtime_error("mode must be manual/idw4/harmonic/idw4-component/harmonic4-component");
    const std::string mode(argv[1]);
    const bool local_idw=mode=="idw4-component", local_harmonic=mode=="harmonic4-component";
    const bool harmonic=mode=="harmonic" || local_harmonic;
    std::string bytes;
    std::array<char,4096> chunk{};
    while (std::cin.read(chunk.data(),chunk.size()) || std::cin.gcount()) {
      bytes.append(chunk.data(),static_cast<std::size_t>(std::cin.gcount()));
      if (bytes.size() > 1048576) throw std::runtime_error("input byte limit");
    }
    input.str(bytes); input.imbue(std::locale::classic());
    if (token() != "P05_INPUT_V1") throw std::runtime_error("protocol version");
    const int n=count(1024), f=count(4096), h=count(16);
    const double alpha=number();
    if (n<3 || f<1 || h<1 || alpha<0 || alpha>1) throw std::runtime_error("input counts/blend");
    Matrix V(n,2), W(n,h), T(3*h,2);
    Eigen::MatrixXi F(f,3);
    Eigen::VectorXi handles(h);
    for (int i=0;i<n;++i) for (int j=0;j<2;++j) V(i,j)=number();
    for (int i=0;i<f;++i) {
      for (int j=0;j<3;++j) F(i,j)=count(n-1);
      const auto a=F(i,0), b=F(i,1), c=F(i,2);
      const double signed_area=(V(b,0)-V(a,0))*(V(c,1)-V(a,1))-(V(b,1)-V(a,1))*(V(c,0)-V(a,0));
      if (a==b || b==c || a==c || std::abs(signed_area)<=1e-12) throw std::runtime_error("invalid rest face");
    }
    std::vector<bool> anchored(static_cast<std::size_t>(n),false);
    for (int j=0;j<h;++j) {
      handles(j)=count(n-1);
      if (anchored[handles(j)]) throw std::runtime_error("duplicate handle");
      anchored[handles(j)]=true;
    }
    for (int j=0;j<h;++j) {
      std::array<double,6> t{};
      for (auto& x:t) x=number();
      for (int k=0;k<3;++k) { T(3*j+k,0)=t[k]; T(3*j+k,1)=t[3+k]; }
    }
    for (int i=0;i<n;++i) {
      double sum=0;
      for (int j=0;j<h;++j) {
        W(i,j)=number();
        if (W(i,j)<0 || W(i,j)>1) throw std::runtime_error("negative/out-of-range manual weight");
        sum+=W(i,j);
      }
      if (std::abs(sum-1)>.001) throw std::runtime_error("manual weights do not sum to one");
    }
    std::string trailing;
    if (input >> trailing) throw std::runtime_error("trailing input");
    const auto setup=Clock::now();
    Eigen::SparseMatrix<double> adjacency;
    igl::adjacency_matrix(F,adjacency);
    adjacency.conservativeResize(n,n); // Include isolated vertices after the last face index.
    const Eigen::SparseMatrix<double,Eigen::RowMajor> A=adjacency;
    std::vector<int> component(static_cast<std::size_t>(n),-1);
    int component_id=0;
    for (int root=0;root<n;++root) if (component[root]<0) {
        std::vector<int> queue{root}; bool has_anchor=false;
        while (!queue.empty()) {
          const int i=queue.back(); queue.pop_back();
          if (component[i]>=0) continue;
          component[i]=component_id; has_anchor=has_anchor||anchored[i];
          for (Eigen::SparseMatrix<double,Eigen::RowMajor>::InnerIterator it(A,i);it;++it)
            if (component[it.col()]<0) queue.push_back(static_cast<int>(it.col()));
        }
        if ((harmonic || local_idw) && !has_anchor) throw std::runtime_error("component_without_anchor");
        ++component_id;
    }
    if (harmonic) {
      const Matrix bc=Matrix::Identity(h,h);
      if (!igl::harmonic(V,F,handles,bc,1,W)) throw std::runtime_error("harmonic solve failed");
    } else if (mode=="idw4" || local_idw) {
      W.setZero();
      for (int i=0;i<n;++i) {
        std::vector<std::pair<double,int>> ds;
        for (int j=0;j<h;++j) if (!local_idw || component[i]==component[handles(j)])
          ds.emplace_back((V.row(i)-V.row(handles(j))).squaredNorm(),j);
        std::sort(ds.begin(),ds.end());
        if (ds.front().first==0) W(i,ds.front().second)=1;
        else {
          double sum=0;
          for (std::size_t j=0;j<std::min<std::size_t>(4,ds.size());++j) {
            W(i,ds[j].second)=ds.front().first/ds[j].first;
            sum+=W(i,ds[j].second);
          }
          W.row(i)/=sum;
        }
      }
    }
    if (!W.allFinite()) throw std::runtime_error("nonfinite generated weights");
    if (local_harmonic) {
      // Research projection only. The runner retains raw harmonic weights and
      // records removed mass, numeric roundoff and pose error independently.
      for (int i=0;i<n;++i) {
        if (W.row(i).minCoeff() < -1e-9 || std::abs(W.row(i).sum()-1)>.001)
          throw std::runtime_error("invalid raw weights");
        std::vector<std::pair<double,int>> ranked;
        for (int j=0;j<h;++j) if (component[i]==component[handles(j)])
          ranked.emplace_back(-(std::max)(0.,W(i,j)),j); // Protect against Win32 max macro.
        std::sort(ranked.begin(),ranked.end());
        Matrix row=Matrix::Zero(1,h); double sum=0;
        for (std::size_t j=0;j<std::min<std::size_t>(4,ranked.size());++j) {
          row(0,ranked[j].second)=-ranked[j].first; sum-=ranked[j].first;
        }
        if (sum<=1e-15) throw std::runtime_error("vertex_without_influence");
        W.row(i)=row/sum;
      }
    }
    Matrix M;
    igl::lbs_matrix(V,W,M);
    const auto setup_ns=nanos(setup);
    const auto evaluate=Clock::now();
    const Matrix U=(V+alpha*(M*T-V)).eval();
    const auto evaluation_ns=nanos(evaluate);
    const auto smooth=Clock::now();
    Matrix proposed=U;
    // A proposal only. Acceptance/rollback is independent and outside this host.
    for (int iteration=0;iteration<8;++iteration) {
      Matrix next=proposed;
      for (int i=0;i<n;++i) if (!anchored[i]) {
        Eigen::RowVector2d sum=Eigen::RowVector2d::Zero(); int degree=0;
        for (Eigen::SparseMatrix<double,Eigen::RowMajor>::InnerIterator it(A,i);it;++it) {
          sum+=proposed.row(it.col()); ++degree;
        }
        if (degree) next.row(i)=.5*proposed.row(i)+.5*sum/degree;
      }
      proposed.swap(next);
    }
    const auto smooth_ns=nanos(smooth);
    if (!U.allFinite() || !proposed.allFinite()) throw std::runtime_error("nonfinite deformation");
    std::cout.imbue(std::locale::classic()); std::cout << std::setprecision(17);
    std::cout << "P05_RESULT_V1 " << n << ' ' << h << ' ' << n << ' ' << setup_ns << ' ' << evaluation_ns << ' ' << smooth_ns << " 0\n";
    emit(W); emit(U); emit(proposed);
    return 0;
  } catch (const std::exception& e) {
    std::cerr << std::string(e.what()).substr(0,512) << '\n'; return 2;
  } catch (...) {
    std::cerr << "unknown exception contained in research process\n"; return 3;
  }
}
