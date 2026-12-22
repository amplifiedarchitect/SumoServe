// sumoserve_reader_nozstd.cpp - SumoServeFileReader for builds without libzstd (the Mac has no zstd and no package manager for it).
// Same class and header layout as engine/src/artifact/sumoserve_reader.cpp; the only difference: Section 0 (the zstd-compressed JSON manifest) is NOT decompressed here,
// the manifest text comes from the sidecar file "<path>.manifest.json" (made once from the same Section 0, e.g. with python zstandard). A file without a sidecar
// (the Engram shard, whose manifest the runner does not read) opens with an empty manifest.
#include <cstring>
#include <fstream>
#include <sstream>

#include "sumoserve/artifact/sumoserve_reader.hpp"
#include "sumoserve/artifact/sumoserve_layout.hpp"

namespace sumoserve::artifact {
namespace {
bool seek_abs(std::FILE* fp, uint64_t off) noexcept {
#if defined(_WIN32)
    return _fseeki64(fp, static_cast<__int64>(off), SEEK_SET) == 0;
#else
    return fseeko(fp, static_cast<off_t>(off), SEEK_SET) == 0;
#endif
}
}  // namespace

void SumoServeFileReader::close() {
    if (fp_) {
        std::fclose(fp_);
        fp_ = nullptr;
    }
    file_size_ = 0;
    manifest_json_.clear();
    experts_.clear();
}

bool SumoServeFileReader::open(const std::string& path, std::string& err) {
    close();
    fp_ = std::fopen(path.c_str(), "rb");
    if (!fp_) {
        err = "Failed to open .sumoserve file: " + path;
        return false;
    }
    uint8_t frame[SUMOSERVE_PAGE_SIZE];
    if (std::fread(frame, 1, SUMOSERVE_PAGE_SIZE, fp_) != SUMOSERVE_PAGE_SIZE) {
        err = "Short read on .sumoserve 4 KiB header frame";
        close();
        return false;
    }
    file_size_ = sumoserve_file_size(fp_);
    if (!sumoserve_parse_header_frame(frame, SUMOSERVE_PAGE_SIZE, file_size_, hdr_, err)) {
        close();
        return false;
    }

    // manifest: sidecar JSON next to the file
    {
        std::ifstream f(path + ".manifest.json", std::ios::binary);
        if (f) {
            std::stringstream ss;
            ss << f.rdbuf();
            manifest_json_ = ss.str();
        }
    }
    if (hdr_.sections[3].byte_length > 0) {
        std::vector<uint8_t> s3;
        if (!read_section(3, s3, err)) {
            close();
            return false;
        }
        size_t n = 0;
        if (!sumoserve_section3_entry_count(hdr_, s3.size(), false, 0, n, err)) {
            close();
            return false;
        }
        if (hdr_.layout == SumoServeLayout::Page16K) {  // padded: the zero entries at the tail are padding, a real entry has a body
            static const uint8_t kZero[sizeof(SumoServeExpertEntry)] = {};
            while (n > 0 && std::memcmp(s3.data() + (n - 1) * sizeof(SumoServeExpertEntry), kZero, sizeof(kZero)) == 0) --n;
        }
        experts_.resize(n);
        if (n) std::memcpy(experts_.data(), s3.data(), n * sizeof(SumoServeExpertEntry));
    }
    return true;
}

bool SumoServeFileReader::manifest_top_string(const char* key, std::string& out) const {
    return sumoserve_manifest_top_value(manifest_json_, key, true, out);
}

bool SumoServeFileReader::manifest_top_uint(const char* key, uint64_t& out) const {
    std::string t;
    if (!sumoserve_manifest_top_value(manifest_json_, key, false, t)) return false;
    out = std::strtoull(t.c_str(), nullptr, 10);
    return true;
}

bool SumoServeFileReader::is_vision_shard() const {
    if (hdr_.profile == SumoServeProfile::VisionShard) return true;
    std::string arch;
    return manifest_top_string("arch", arch) && arch == "inkling2_vision";
}

bool SumoServeFileReader::read_at(uint64_t abs_offset, void* dst, size_t bytes, std::string& err) const {
    if (!fp_) {
        err = "File not open";
        return false;
    }
    if (!seek_abs(fp_, abs_offset)) {
        err = "Seek failed at offset " + std::to_string(abs_offset);
        return false;
    }
    if (std::fread(dst, 1, bytes, fp_) != bytes) {
        err = "Short read at offset " + std::to_string(abs_offset);
        return false;
    }
    return true;
}

bool SumoServeFileReader::read_section(uint32_t section_id, std::vector<uint8_t>& out, std::string& err) const {
    if (section_id >= SUMOSERVE_NUM_SECTIONS) {
        err = "Invalid section_id";
        return false;
    }
    const auto& sec = hdr_.sections[section_id];
    out.resize(static_cast<size_t>(sec.byte_length));
    if (sec.byte_length == 0) return true;
    return read_at(sec.file_offset, out.data(), out.size(), err);
}

bool SumoServeFileReader::read_expert_body(size_t dir_index, std::vector<uint8_t>& out, std::string& err) const {
    if (dir_index >= experts_.size()) {
        err = "Expert directory index out of bounds";
        return false;
    }
    const auto& e = experts_[dir_index];
    out.resize(e.body_bytes);
    return read_at(hdr_.sections[4].file_offset + e.body_offset, out.data(), e.body_bytes, err);
}

}  // namespace sumoserve::artifact
