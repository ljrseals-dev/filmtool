#pragma once
#include "native/core/frame_buffer.hpp"
#include <cmath>
#include <iomanip>
#include <locale>
#include <sstream>
#include <string>
#include <vector>
namespace filmtool::native::fx {
struct WordToken { std::string text{}; double start_sec{0.0}; double end_sec{0.0}; };
struct EdlSegment { double in_sec{0.0}; double out_sec{0.0}; std::size_t first_word{0U}; std::size_t last_word_exclusive{0U}; };
namespace detail {
[[nodiscard]] inline bool valid_words(const std::vector<WordToken>& words) noexcept {
 double ps=-1.0,pe=-1.0;
 for(const auto& w:words) {
  if(!std::isfinite(w.start_sec)||!std::isfinite(w.end_sec)||w.start_sec<0.0||
     w.end_sec<=w.start_sec||w.start_sec<ps||w.end_sec<pe) return false;
  ps=w.start_sec; pe=w.end_sec;
 }
 return true;
}
[[nodiscard]] inline std::string json_escape(const std::string& s) {
 std::ostringstream out;
 for(unsigned char c:s) {
  switch(c) {
   case '"': out<<"\\\""; break; case '\\': out<<"\\\\"; break;
   case '\b': out<<"\\b"; break; case '\f': out<<"\\f"; break;
   case '\n': out<<"\\n"; break; case '\r': out<<"\\r"; break; case '\t': out<<"\\t"; break;
   default: if(c<0x20U) { static constexpr char h[]="0123456789abcdef"; out<<"\\u00"<<h[(c>>4U)&15U]<<h[c&15U]; }
            else out<<static_cast<char>(c);
  }
 }
 return out.str();
}
}
[[nodiscard]] inline core::Result<std::vector<EdlSegment>>
build_edl_strip_silence(const std::vector<WordToken>& words,double max_gap_sec=0.35) {
 if(words.empty()) return core::Result<std::vector<EdlSegment>>::failure(core::ErrorCode::EmptyBuffer,"No transcript words");
 if(!detail::valid_words(words)||!std::isfinite(max_gap_sec)||max_gap_sec<0.0)
  return core::Result<std::vector<EdlSegment>>::failure(core::ErrorCode::InvalidParameter,"Invalid word timecodes or gap threshold");
 std::vector<EdlSegment> out;
 EdlSegment cur{words[0].start_sec,words[0].end_sec,0U,1U};
 for(std::size_t i=1U;i<words.size();++i) {
  if(words[i].start_sec-cur.out_sec<=max_gap_sec) { cur.out_sec=std::max(cur.out_sec,words[i].end_sec); cur.last_word_exclusive=i+1U; }
  else { out.push_back(cur); cur={words[i].start_sec,words[i].end_sec,i,i+1U}; }
 }
 out.push_back(cur);
 return core::Result<std::vector<EdlSegment>>::success(std::move(out));
}
[[nodiscard]] inline core::Result<EdlSegment>
build_edl_for_word_range(const std::vector<WordToken>& words,std::size_t first,std::size_t last) {
 if(words.empty()) return core::Result<EdlSegment>::failure(core::ErrorCode::EmptyBuffer,"No transcript words");
 if(!detail::valid_words(words)||first>=last||last>words.size())
  return core::Result<EdlSegment>::failure(core::ErrorCode::InvalidParameter,"Invalid word selection or timecodes");
 return core::Result<EdlSegment>::success({words[first].start_sec,words[last-1U].end_sec,first,last});
}
[[nodiscard]] inline core::Result<std::string>
serialize_word_tokens_json(const std::vector<WordToken>& words) {
 if(words.empty()) return core::Result<std::string>::failure(core::ErrorCode::EmptyBuffer,"No transcript words");
 if(!detail::valid_words(words)) return core::Result<std::string>::failure(core::ErrorCode::InvalidParameter,"Invalid word timecodes");
 std::ostringstream out; out.imbue(std::locale::classic()); out<<std::setprecision(17)<<"{\"words\":[";
 for(std::size_t i=0U;i<words.size();++i) {
  if(i) out<<',';
  out<<"{\"text\":\""<<detail::json_escape(words[i].text)<<"\",\"start_sec\":"<<words[i].start_sec<<",\"end_sec\":"<<words[i].end_sec<<'}';
 }
 out<<"]}";
 if(!out.good()) return core::Result<std::string>::failure(core::ErrorCode::IoError,"Transcript JSON serialization failed");
 return core::Result<std::string>::success(out.str());
}
} // namespace filmtool::native::fx
