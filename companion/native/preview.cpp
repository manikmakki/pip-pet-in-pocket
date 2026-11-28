#include "face.hpp"
#include <filesystem>
#include <iomanip>
#include <sstream>

using namespace companion;
int main(int argc, char **argv) {
    if (argc != 3)
        return 1;
    const std::string dir = argv[1];
    std::filesystem::create_directories(dir);
    Clip clip;
    if (!clip.load(argv[2]))
        return 2;
    Face face;
    face.idle(0);
    Renderer renderer;
    std::vector<uint32_t> pixels;
    for (int i = 0; i < 210; i++) {
        double t = i / 30.;
        if (i == 15)
            face.blink(t);
        if (i == 35)
            face.touch(true, 410, 100, t);
        if (i >= 36 && i < 85)
            face.touch(true, float(240 + 145 * std::sin((i - 36) * .11)), 100, t);
        if (i == 85)
            face.touch(false, 240, 100, t);
        if (i == 115)
            face.play(&clip, t);
        face.update(t, 1. / 30);
        renderer.draw(face.pose(), face.gazeX, face.gazeY, t, pixels, true);
        std::ostringstream filename;
        filename << dir << '/' << std::setw(3) << std::setfill('0') << i << ".ppm";
        Renderer::savePPM(filename.str(), pixels);
    }
    for (const auto &name : expressions()) {
        renderer.draw(expression(name), 0, 0, 0, pixels, true);
        Renderer::savePPM(dir + "/" + name + ".ppm", pixels);
    }
}
